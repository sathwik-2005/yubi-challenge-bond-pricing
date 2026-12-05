"""Street-convention pricing, accrued interest, risk measures and yield solver."""
from dataclasses import dataclass
from datetime import date
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext

from .daycount import CONVENTIONS, days, year_fraction
from .schedule import adjust, build_schedule

CTX = Context(prec=28, rounding=ROUND_HALF_EVEN)
HUNDRED, ONE, ZERO = Decimal(100), Decimal(1), Decimal(0)


@dataclass(frozen=True)
class Bond:
    isin: str
    issue: date
    maturity: date
    coupon: Decimal                 # annual rate, 0.075 = 7.5%
    frequency: int = 2
    daycount: str = "30/360"
    redemption: Decimal = HUNDRED
    business_day: str = "none"
    holidays: frozenset = frozenset()

    def __post_init__(self):
        if self.daycount not in CONVENTIONS:
            raise ValueError(f"unknown day count: {self.daycount}")
        if not self.coupon.is_finite() or self.coupon < 0:
            raise ValueError("coupon must be finite and non-negative")
        if not self.redemption.is_finite() or self.redemption <= 0:
            raise ValueError("redemption must be positive")


@dataclass(frozen=True)
class CashFlow:
    accrual_end: date
    pay_date: date
    interest: Decimal
    principal: Decimal
    exponent: Decimal               # discounting time in coupon periods from settlement

    @property
    def amount(self):
        return self.interest + self.principal


def _fraction(start, end, p, bond):
    """Interest year fraction of [start, end] inside period p."""
    if bond.daycount == "ACT/ACT-ICMA":
        return Decimal((end - start).days) / ((p.end - p.ref_start).days * bond.frequency)
    return year_fraction(start, end, bond.daycount)


def _coupon(p, bond):
    regular = p.start == p.ref_start
    # 30/360 and ICMA pay level coupons on regular periods
    if regular and bond.daycount in ("30/360", "30E/360", "ACT/ACT-ICMA"):
        return HUNDRED * bond.coupon / bond.frequency
    return HUNDRED * bond.coupon * _fraction(p.start, p.end, p, bond)


def cashflows(bond: Bond, settle: date):
    """Return (future cash flows, accrued interest) per 100 face."""
    if not bond.issue <= settle < bond.maturity:
        raise ValueError("settlement must be in [issue, maturity)")
    with localcontext(CTX):
        live = [p for p in build_schedule(bond.issue, bond.maturity, bond.frequency) if p.end > settle]
        first = live[0]
        accrued = HUNDRED * bond.coupon * _fraction(first.start, settle, first, bond)
        # w = fraction of a regular period from settlement to the next coupon
        if bond.daycount in ("30/360", "30E/360"):
            e = Decimal(360) / bond.frequency
            to_start = days(first.ref_start, settle, bond.daycount)
            length = days(first.ref_start, first.end, bond.daycount) if first.start != first.ref_start else e
            w = (Decimal(length) - to_start) / e
        else:
            w = Decimal((first.end - settle).days) / (first.end - first.ref_start).days
        flows = [
            CashFlow(p.end, adjust(p.end, bond.business_day, bond.holidays), _coupon(p, bond),
                     bond.redemption if p.end == bond.maturity else ZERO, w + i)
            for i, p in enumerate(live)
        ]
        return flows, accrued


def _discount_factors(flows, base):
    """base**-exponent. One fractional power, then one multiply per later period."""
    step = ONE / base
    df = step ** flows[0].exponent
    for _ in flows:
        yield df
        df *= step


def _dirty_and_slope(flows, freq, y):
    base = ONE + y / freq
    if base <= 0:
        raise ValueError("yield below -frequency is undefined")
    pv = weighted = ZERO
    for f, df in zip(flows, _discount_factors(flows, base)):
        v = f.amount * df
        pv += v
        weighted += v * f.exponent
    return pv, -weighted / (freq * base)


@dataclass(frozen=True)
class Valuation:
    clean: Decimal
    dirty: Decimal
    accrued: Decimal
    yield_: Decimal
    macaulay: Decimal
    modified: Decimal
    convexity: Decimal
    dv01: Decimal


def value_from_yield(bond: Bond, settle: date, y: Decimal) -> Valuation:
    flows, accrued = cashflows(bond, settle)
    with localcontext(CTX):
        f = Decimal(bond.frequency)
        dirty, slope = _dirty_and_slope(flows, f, y)
        base = ONE + y / f
        second = sum((c.amount * df * c.exponent * (c.exponent + 1)
                      for c, df in zip(flows, _discount_factors(flows, base))), ZERO)
        modified = -slope / dirty
        return Valuation(dirty - accrued, dirty, accrued, y, modified * base, modified,
                         second / (dirty * f * f * base * base), -slope / 10000)


def yield_from_clean(bond: Bond, settle: date, clean: Decimal) -> Decimal:
    """Safeguarded Newton: stays inside a shrinking bracket, bisects if Newton escapes."""
    if not clean.is_finite() or clean <= 0:
        raise ValueError("price must be positive and finite")
    flows, accrued = cashflows(bond, settle)
    with localcontext(CTX):
        f, target = Decimal(bond.frequency), clean + accrued
        lo, hi = -f * Decimal("0.99"), Decimal(1)
        if _dirty_and_slope(flows, f, lo)[0] < target:
            raise ValueError("price too high to solve")
        while _dirty_and_slope(flows, f, hi)[0] > target:
            hi *= 2
            if hi > Decimal("1e9"):
                raise ValueError("price too low to solve")
        y = min(max(bond.coupon, lo), hi)
        for _ in range(200):
            pv, slope = _dirty_and_slope(flows, f, y)
            err = pv - target
            if abs(err) < Decimal("1e-16"):
                return y
            lo, hi = (y, hi) if err > 0 else (lo, y)
            nxt = y - err / slope if slope else lo
            if not lo < nxt < hi:
                nxt = (lo + hi) / 2
            if abs(nxt - y) < Decimal("1e-20"):
                return nxt
            y = nxt
        raise ArithmeticError("yield solver did not converge")
