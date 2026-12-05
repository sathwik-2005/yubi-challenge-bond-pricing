"""Run the engine end to end on a JSON portfolio: python -m bondengine.cli data/sample.json"""
import json
import sys
from datetime import date
from decimal import Decimal

from .market import ZeroCurve, price_elasticity, price_on_curve, z_spread
from .pricing import Bond, value_from_yield, yield_from_clean


def load_bond(r: dict) -> Bond:
    return Bond(r["isin"], date.fromisoformat(r["issue"]), date.fromisoformat(r["maturity"]),
                Decimal(r["coupon"]), r["frequency"], r["daycount"],
                Decimal(r.get("redemption", "100")), r.get("business_day", "none"),
                frozenset(date.fromisoformat(h) for h in r.get("holidays", [])))


def run(doc: dict) -> dict:
    settle = date.fromisoformat(doc["settlement"])
    curve = ZeroCurve(tuple(Decimal(t) for t, _ in doc["curve"]), tuple(Decimal(r) for _, r in doc["curve"]))
    out, errors = [], []
    for r in doc["bonds"]:
        try:  # one bad term sheet must not stop the batch
            b = load_bond(r)
            y = yield_from_clean(b, settle, Decimal(r["clean_price"]))
            v = value_from_yield(b, settle, y)
            row = {"isin": b.isin, "ytm": y, "accrued": v.accrued, "dirty": v.dirty,
                   "mod_duration": v.modified, "convexity": v.convexity, "dv01": v.dv01,
                   "curve_clean": price_on_curve(b, settle, curve)[0],
                   "z_spread": z_spread(b, settle, curve, Decimal(r["clean_price"]))}
            out.append({k: v if k == "isin" else f"{v:.8f}" for k, v in row.items()})
        except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
            errors.append({"isin": r.get("isin"), "error": str(exc)})
    result = {"settlement": doc["settlement"], "bonds": out, "errors": errors}
    if "demand" in doc:
        e = price_elasticity([Decimal(p) for p, _ in doc["demand"]], [Decimal(q) for _, q in doc["demand"]])
        result["elasticity"] = {"value": f"{e.elasticity:.6f}", "std_error": f"{e.std_error:.6f}",
                                "r_squared": f"{e.r_squared:.6f}", "n": e.observations}
    return result


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: python -m bondengine.cli <portfolio.json>")
    with open(sys.argv[1]) as fh:
        print(json.dumps(run(json.load(fh, parse_float=Decimal)), indent=2))


if __name__ == "__main__":
    main()
