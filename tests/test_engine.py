import json
import random
import unittest
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path

from bondengine.cli import run
from bondengine.daycount import CONVENTIONS, days, year_fraction
from bondengine.market import ZeroCurve, price_elasticity, price_on_curve, z_spread
from bondengine.pricing import Bond, cashflows, value_from_yield, yield_from_clean
from bondengine.schedule import add_months, adjust, build_schedule

BOND = Bond("T", date(2024, 3, 15), date(2034, 3, 15), D("0.07"))
CURVE = ZeroCurve((D("0.5"), D(2), D(10)), (D("0.06"), D("0.065"), D("0.07")))
SETTLE = date(2026, 12, 7)


def random_cases(n=200, seed=7):
    rng = random.Random(seed)
    for i in range(n):
        issue = date(2020, 1, 1) + timedelta(rng.randrange(2000))
        maturity = issue + timedelta(rng.randrange(40, 11000))
        bond = Bond(f"R{i}", issue, maturity, D(rng.randrange(0, 1500)) / 10000,
                    rng.choice((1, 2, 4, 12)), rng.choice(CONVENTIONS))
        settle = issue + timedelta(rng.randrange((maturity - issue).days))
        yield bond, settle, D(rng.randrange(-100, 3000)) / 10000


class EngineTests(unittest.TestCase):
    def test_par_bond_on_coupon_date(self):
        v = value_from_yield(BOND, date(2027, 3, 15), D("0.07"))
        assert v.accrued == 0
        assert abs(v.clean - 100) < D("1e-20")

    def test_price_yield_round_trip_random(self):
        for bond, settle, y in random_cases():
            v = value_from_yield(bond, settle, y)
            if v.clean > 0:
                assert abs(yield_from_clean(bond, settle, v.clean) - y) < D("1e-12"), bond

    def test_price_falls_and_is_convex_in_yield(self):
        for bond, settle, y in random_cases(60):
            h = D("0.001")
            down, mid, up = (value_from_yield(bond, settle, y + s).dirty for s in (-h, D(0), h))
            assert down > mid > up
            assert down + up - 2 * mid > 0

    def test_risk_measures_match_finite_differences(self):
        h = D("0.00001")
        v = value_from_yield(BOND, SETTLE, D("0.072"))
        down = value_from_yield(BOND, SETTLE, D("0.072") - h).dirty
        up = value_from_yield(BOND, SETTLE, D("0.072") + h).dirty
        assert abs((down - up) / (2 * h * v.dirty) - v.modified) < D("1e-6")
        assert abs((down + up - 2 * v.dirty) / (h * h * v.dirty) - v.convexity) < D("1e-4")

    def test_deterministic(self):
        doc = json.loads((Path(__file__).parents[1] / "data" / "sample.json").read_text())
        assert json.dumps(run(doc)) == json.dumps(run(doc))

    def test_day_counts(self):
        for start, end, conv, expected in [
            (date(2026, 1, 31), date(2026, 3, 31), "30/360", 60),
            (date(2026, 2, 28), date(2026, 8, 31), "30/360", 180),
            (date(2026, 2, 28), date(2026, 3, 31), "30E/360", 32),
            (date(2028, 2, 28), date(2028, 3, 1), "ACT/365F", 2),
        ]:
            with self.subTest(start=start, end=end, conv=conv, expected=expected):
                assert days(start, end, conv) == expected

    def test_isda_splits_at_year_boundary(self):
        got = year_fraction(date(2027, 12, 1), date(2028, 2, 1), "ACT/ACT-ISDA")
        assert abs(got - (D(31) / 365 + D(31) / 366)) < D("1e-25")

    def test_end_of_month_schedule_does_not_drift(self):
        ends = [p.end for p in build_schedule(date(2026, 2, 28), date(2028, 2, 29), 2)]
        assert ends == [date(2026, 8, 31), date(2027, 2, 28), date(2027, 8, 31), date(2028, 2, 29)]
        assert add_months(date(2026, 1, 30), 1) == date(2026, 2, 28)

    def test_short_front_stub_pays_less(self):
        b = Bond("S", date(2026, 5, 1), date(2028, 3, 15), D("0.08"))
        flows, _ = cashflows(b, date(2026, 5, 1))
        assert 0 < flows[0].interest < flows[1].interest == D(4)

    def test_business_day_rules(self):
        sat = date(2027, 7, 31)
        assert adjust(sat, "following") == date(2027, 8, 2)
        assert adjust(sat, "modified_following") == date(2027, 7, 30)

    def test_settlement_out_of_range(self):
        for settle in [date(2024, 3, 14), BOND.maturity]:
            with self.subTest(settle=settle):
                with self.assertRaises(ValueError):
                    cashflows(BOND, settle)

    def test_bad_term_sheet_rejected(self):
        for kwargs in [
            {"coupon": D("-0.01")}, {"coupon": D("NaN")}, {"redemption": D(0)}, {"daycount": "ACT/366"},
        ]:
            with self.subTest(kwargs=kwargs):
                base = dict(isin="X", issue=BOND.issue, maturity=BOND.maturity, coupon=D("0.07"))
                with self.assertRaises(ValueError):
                    Bond(**{**base, **kwargs})

    def test_bad_price_rejected(self):
        for price in [D(0), D(-5), D("NaN"), D("Infinity")]:
            with self.subTest(price=price):
                with self.assertRaises(ValueError):
                    yield_from_clean(BOND, SETTLE, price)

    def test_distressed_and_negative_yields_solve(self):
        assert yield_from_clean(BOND, SETTLE, D(5)) > 1
        assert yield_from_clean(BOND, SETTLE, D(200)) < 0

    def test_z_spread_recovers_input_spread(self):
        clean, _ = price_on_curve(BOND, SETTLE, CURVE, D("0.015"))
        assert abs(z_spread(BOND, SETTLE, CURVE, clean) - D("0.015")) < D("1e-12")

    def test_curve_validation_and_nodes(self):
        assert CURVE.rate(D(2)) == D("0.065")
        assert CURVE.rate(D(50)) == D("0.07")
        with self.assertRaises(ValueError):
            ZeroCurve((D(2), D(1)), (D(0), D(0)))

    def test_elasticity_recovers_known_value(self):
        prices = [D(p) for p in (95, 98, 100, 103)]
        quantities = [(D(20) - D("2.5") * p.ln()).exp() for p in prices]
        e = price_elasticity(prices, quantities)
        assert abs(e.elasticity + D("2.5")) < D("1e-18")
        assert e.std_error < D("1e-10")

    def test_elasticity_rejects_unusable_data(self):
        for p, q in [([1, 1, 1], [1, 2, 3]), ([1, 2], [2, 1]), ([1, 2, 3], [1, 0, 2])]:
            with self.subTest(p=p, q=q):
                with self.assertRaises(ValueError):
                    price_elasticity([D(v) for v in p], [D(v) for v in q])

    def test_accrued_and_discount_time_bounds(self):
        """0 <= accrued <= next coupon, and discount times never negative or out of order."""
        rng = random.Random(3)
        for bond, _, _ in random_cases(400, seed=5):
            for _ in range(10):
                settle = bond.issue + timedelta(rng.randrange((bond.maturity - bond.issue).days))
                flows, accrued = cashflows(bond, settle)
                assert 0 <= accrued <= flows[0].interest + D("1e-20"), (bond, settle)
                assert flows[0].exponent >= 0, (bond, settle)
                assert all(a.exponent < b.exponent for a, b in zip(flows, flows[1:]))


if __name__ == "__main__":
    unittest.main()
