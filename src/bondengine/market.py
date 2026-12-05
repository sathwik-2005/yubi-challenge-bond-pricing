"""Zero-curve pricing, Z-spread, and price elasticity of demand."""
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from .pricing import CTX, cashflows


@dataclass(frozen=True)
class ZeroCurve:
    """Continuously compounded zero rates. Linear in rate*time (piecewise-flat forwards)."""
    times: tuple   # years, ACT/365F from valuation date
    rates: tuple

    def __post_init__(self):
        if not self.times or len(self.times) != len(self.rates):
            raise ValueError("curve needs matching, non-empty times and rates")
        if self.times[0] <= 0 or any(a >= b for a, b in zip(self.times, self.times[1:])):
            raise ValueError("curve times must be positive and strictly increasing")

    def rate(self, t: Decimal) -> Decimal:
        ts, rs = self.times, self.rates
        if t <= ts[0]:
            return rs[0]
        if t >= ts[-1]:
            return rs[-1]
        i = bisect_right(ts, t)
        w = (t - ts[i - 1]) / (ts[i] - ts[i - 1])
        return ((1 - w) * rs[i - 1] * ts[i - 1] + w * rs[i] * ts[i]) / t


def price_on_curve(bond, settle: date, curve: ZeroCurve, spread=Decimal(0)):
    """Return (clean, dirty). Discounts to adjusted payment dates."""
    flows, accrued = cashflows(bond, settle)
    with localcontext(CTX):
        dirty = Decimal(0)
        for f in flows:
            t = Decimal((f.pay_date - settle).days) / 365
            dirty += f.amount * (-(curve.rate(t) + spread) * t).exp()
        return dirty - accrued, dirty


def z_spread(bond, settle, curve, clean: Decimal) -> Decimal:
    with localcontext(CTX):
        lo, hi = Decimal("-0.5"), Decimal("2")
        if not price_on_curve(bond, settle, curve, hi)[0] <= clean <= price_on_curve(bond, settle, curve, lo)[0]:
            raise ValueError("price outside solvable spread range")
        for _ in range(60):
            mid = (lo + hi) / 2
            if price_on_curve(bond, settle, curve, mid)[0] > clean:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2


@dataclass(frozen=True)
class Elasticity:
    elasticity: Decimal
    std_error: Decimal
    r_squared: Decimal
    observations: int


def price_elasticity(prices, quantities) -> Elasticity:
    """OLS slope of ln(quantity) on ln(price): constant-elasticity demand model."""
    n = len(prices)
    if n != len(quantities) or n < 3:
        raise ValueError("need at least 3 paired observations")
    if any(not v.is_finite() or v <= 0 for v in (*prices, *quantities)):
        raise ValueError("prices and quantities must be positive")
    if len(set(prices)) < 2:
        raise ValueError("elasticity is unidentifiable without price variation")
    with localcontext(CTX):
        x = [p.ln() for p in prices]
        y = [q.ln() for q in quantities]
        mx, my = sum(x) / n, sum(y) / n
        sxx = sum((a - mx) ** 2 for a in x)
        syy = sum((b - my) ** 2 for b in y)
        slope = sum((a - mx) * (b - my) for a, b in zip(x, y)) / sxx
        sse = max(syy - slope * slope * sxx, Decimal(0))
        r2 = 1 - sse / syy if syy else Decimal(1)
        return Elasticity(slope, (sse / (n - 2) / sxx).sqrt(), r2, n)
