"""Business-day and month helpers, and the synthetic bank holiday calendar."""
from __future__ import annotations

import calendar
from datetime import date, timedelta

# Fixed-date national holidays plus a few festival dates per year (approximate,
# synthetic: good enough to test "disbursed on a holiday" logic).
_FESTIVALS = {
    2023: ["2023-03-08", "2023-03-30", "2023-04-07", "2023-11-13", "2023-11-27", "2023-12-25"],
    2024: ["2024-03-25", "2024-03-29", "2024-04-11", "2024-11-01", "2024-11-15", "2024-12-25"],
    2025: ["2025-03-14", "2025-03-31", "2025-04-18", "2025-10-21", "2025-11-05", "2025-12-25"],
    2026: ["2026-03-04", "2026-03-20", "2026-04-03", "2026-11-09", "2026-11-24", "2026-12-25"],
    2027: ["2027-03-22", "2027-03-26", "2027-03-10"],
}


def holidays(year_from: int = 2015, year_to: int = 2027) -> list[tuple[date, str, str]]:
    """(date, name, state) rows. State 'ALL' means a national holiday."""
    out = []
    for y in range(year_from, year_to + 1):
        out += [
            (date(y, 1, 26), "Republic Day", "ALL"),
            (date(y, 5, 1), "Maharashtra Day", "Maharashtra"),
            (date(y, 8, 15), "Independence Day", "ALL"),
            (date(y, 10, 2), "Gandhi Jayanti", "ALL"),
        ]
        for d in _FESTIVALS.get(y, []):
            out.append((date.fromisoformat(d), "Festival holiday", "ALL"))
        # 2nd and 4th Saturdays are bank holidays in India.
        for m in range(1, 13):
            sats = [d for d in _month_days(y, m) if d.weekday() == 5]
            out += [(sats[1], "Second Saturday", "ALL"), (sats[3], "Fourth Saturday", "ALL")]
    return sorted(set(out))


def _month_days(y: int, m: int):
    return [date(y, m, d) for d in range(1, calendar.monthrange(y, m)[1] + 1)]


NATIONAL_HOLIDAYS = {d for d, _, s in holidays() if s == "ALL"}


def is_business_day(d: date) -> bool:
    return d.weekday() != 6 and d not in NATIONAL_HOLIDAYS


def next_business_day(d: date) -> date:
    while not is_business_day(d):
        d += timedelta(days=1)
    return d


def month_end(d: date) -> date:
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


def add_months(d: date, n: int, day: int | None = None) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    y += d.year
    m += 1
    dd = day if day is not None else d.day
    return date(y, m, min(dd, calendar.monthrange(y, m)[1]))


def month_ends(start: date, end: date) -> list[date]:
    out, d = [], month_end(start)
    while d <= end:
        out.append(d)
        d = month_end(add_months(d, 1, 1))
    return out


def months_between(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + (b.month - a.month)
