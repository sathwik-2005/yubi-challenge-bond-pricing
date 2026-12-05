"""Day-count conventions. All results are exact Decimals under the active context."""
import calendar
from datetime import date
from decimal import Decimal

CONVENTIONS = ("30/360", "30E/360", "ACT/360", "ACT/365F", "ACT/ACT-ISDA", "ACT/ACT-ICMA")


def _month_end_feb(d: date) -> bool:
    return d.month == 2 and d.day == calendar.monthrange(d.year, 2)[1]


def days(start: date, end: date, conv: str) -> int:
    if conv == "30/360":  # US (NASD/SIA) rules including February month-end
        d1, d2 = start.day, end.day
        if _month_end_feb(start):
            if _month_end_feb(end):
                d2 = 30
            d1 = 30
        if d2 == 31 and d1 >= 30:
            d2 = 30
        d1 = min(d1, 30)
    elif conv == "30E/360":
        d1, d2 = min(start.day, 30), min(end.day, 30)
    else:
        return (end - start).days
    return 360 * (end.year - start.year) + 30 * (end.month - start.month) + d2 - d1


def year_fraction(start: date, end: date, conv: str) -> Decimal:
    """Year fraction for every convention except ACT/ACT-ICMA (needs a coupon period)."""
    if start > end:
        raise ValueError("start after end")
    if conv in ("30/360", "30E/360", "ACT/360"):
        return Decimal(days(start, end, conv)) / 360
    if conv == "ACT/365F":
        return Decimal((end - start).days) / 365
    if conv == "ACT/ACT-ISDA":
        total, cur = Decimal(0), start
        while cur < end:
            stop = min(end, date(cur.year + 1, 1, 1))
            total += Decimal((stop - cur).days) / (366 if calendar.isleap(cur.year) else 365)
            cur = stop
        return total
    raise ValueError(f"unsupported convention for year_fraction: {conv}")
