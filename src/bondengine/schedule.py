"""Backward-generated coupon schedules with end-of-month handling and short front stubs."""
import calendar
from dataclasses import dataclass
from datetime import date, timedelta


def add_months(d: date, months: int, eom: bool = False) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 + months, 12)
    last = calendar.monthrange(y, m + 1)[1]
    return date(y, m + 1, last if eom else min(d.day, last))


def is_eom(d: date) -> bool:
    return d.day == calendar.monthrange(d.year, d.month)[1]


def adjust(d: date, rule: str, holidays: frozenset = frozenset()) -> date:
    """Business-day roll for payment dates. Accrual dates stay unadjusted."""
    def bad(x):
        return x.weekday() >= 5 or x in holidays

    def roll(x, step):
        while bad(x):
            x += timedelta(days=step)
        return x

    if rule == "none":
        return d
    if rule == "following":
        return roll(d, 1)
    if rule == "modified_following":
        f = roll(d, 1)
        return f if f.month == d.month else roll(d, -1)
    raise ValueError(f"unknown business-day rule: {rule}")


@dataclass(frozen=True)
class Period:
    start: date       # accrual start (issue date for a stub)
    end: date         # accrual end, unadjusted
    ref_start: date   # notional regular period, used for stub fractions


def build_schedule(issue: date, maturity: date, frequency: int) -> list:
    if frequency not in (1, 2, 4, 12):
        raise ValueError("frequency must be 1, 2, 4 or 12")
    if maturity <= issue:
        raise ValueError("maturity must be after issue")
    step, eom, periods, i, end = 12 // frequency, is_eom(maturity), [], 1, maturity
    while end > issue:
        # offset from maturity each time so day-of-month never drifts
        ref = add_months(maturity, -step * i, eom)
        periods.append(Period(max(ref, issue), end, ref))
        end, i = ref, i + 1
    return periods[::-1]
