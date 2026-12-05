"""Independent cross-check against QuantLib (dev dependency only): yield -> dirty, accrued."""
import random
import sys
from datetime import date, timedelta
from decimal import Decimal as D

import QuantLib as ql

from bondengine.pricing import Bond, value_from_yield
from bondengine.schedule import add_months, build_schedule, is_eom

FREQ = {1: ql.Annual, 2: ql.Semiannual, 4: ql.Quarterly, 12: ql.Monthly}


def qd(d):
    return ql.Date(d.day, d.month, d.year)


def compare(conv, n=500, seed=11):
    rng = random.Random(seed)
    worst_acc = worst_dirty = 0.0
    feb_count, feb_worst = 0, 0.0
    for _ in range(n):
        freq = rng.choice((1, 2, 4))
        # regular schedules with day <= 28: stubs and month-end rules are covered by unit tests
        issue = date(rng.randrange(2018, 2026), rng.randrange(1, 13), rng.randrange(1, 29))
        maturity = add_months(issue, (12 // freq) * rng.randrange(2, 30))
        settle = issue + timedelta(rng.randrange((maturity - issue).days - 10))
        coupon, y = rng.randrange(100, 1200) / 10000, rng.randrange(100, 1500) / 10000
        sched = ql.Schedule(qd(issue), qd(maturity), ql.Period(FREQ[freq]), ql.NullCalendar(),
                            ql.Unadjusted, ql.Unadjusted, ql.DateGeneration.Backward, is_eom(maturity))
        dc = (ql.Thirty360(ql.Thirty360.USA) if conv == "30/360"
              else ql.ActualActual(ql.ActualActual.ISMA, sched))
        qb = ql.FixedRateBond(0, 100.0, sched, [coupon], dc)
        ql.Settings.instance().evaluationDate = qd(settle)
        q_acc = qb.accruedAmount(qd(settle))
        q_dirty = qb.dirtyPrice(y, dc, ql.Compounded, FREQ[freq], qd(settle))
        v = value_from_yield(Bond("P", issue, maturity, D(str(coupon)), freq, conv), settle, D(str(y)))
        acc_diff, dirty_diff = abs(float(v.accrued) - q_acc), abs(float(v.dirty) - q_dirty)
        ends = [p.end for p in build_schedule(issue, maturity, freq)]
        if conv == "30/360" and any(d.month == 2 and is_eom(d) for d in ends):
            # known difference: QuantLib re-counts each period under the Feb rule,
            # we discount regular periods as exactly one period (street convention)
            feb_count, feb_worst = feb_count + 1, max(feb_worst, dirty_diff)
            continue
        worst_acc, worst_dirty = max(worst_acc, acc_diff), max(worst_dirty, dirty_diff)
    print(f"{conv:14s} compared={n - feb_count} max|accrued diff|={worst_acc:.2e} max|dirty diff|={worst_dirty:.2e}")
    if feb_count:
        print(f"{'':14s} Feb month-end schedules reported separately={feb_count} max|dirty diff|={feb_worst:.2e}")
    return max(worst_acc, worst_dirty)


if __name__ == "__main__":
    worst = max(compare(c) for c in ("30/360", "ACT/ACT-ICMA"))
    sys.exit(0 if worst < 1e-8 else 1)
