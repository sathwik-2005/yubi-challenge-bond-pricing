"""Latency per operation on a 10-year semi-annual bond."""
import time
from datetime import date
from decimal import Decimal as D

from bondengine.market import ZeroCurve, price_on_curve, z_spread
from bondengine.pricing import Bond, value_from_yield, yield_from_clean

bond = Bond("B", date(2024, 3, 15), date(2034, 3, 15), D("0.07"))
curve = ZeroCurve((D("0.5"), D(2), D(10)), (D("0.06"), D("0.065"), D("0.07")))
settle = date(2026, 12, 7)


def bench(name, fn, n):
    times = []
    for _ in range(n):
        t = time.perf_counter()
        fn()
        times.append((time.perf_counter() - t) * 1000)
    times.sort()
    print(f"{name:20s} p50={times[n // 2]:.3f}ms p99={times[int(n * .99)]:.3f}ms "
          f"throughput={n / sum(times) * 1000:,.0f}/s")


bench("value_from_yield", lambda: value_from_yield(bond, settle, D("0.072")), 1000)
bench("yield_from_clean", lambda: yield_from_clean(bond, settle, D("99.5")), 1000)
bench("price_on_curve", lambda: price_on_curve(bond, settle, curve), 500)
bench("z_spread", lambda: z_spread(bond, settle, curve, D("99.5")), 100)
