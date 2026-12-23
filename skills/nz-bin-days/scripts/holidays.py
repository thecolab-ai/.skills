"""National public holidays, used only to warn that a bin day may move."""
from __future__ import annotations

from datetime import date, timedelta

# Te Kāhui o Matariki Public Holiday Act 2022, Schedule 1.
MATARIKI = {
    2026: (7, 10), 2027: (6, 25), 2028: (7, 14), 2029: (7, 6), 2030: (6, 21),
    2031: (7, 11), 2032: (7, 2), 2033: (6, 24), 2034: (7, 7), 2035: (6, 29),
}


def _easter(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


def _monday(year: int, month: int, nth: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(-first.weekday()) % 7 + 7 * (nth - 1))


def national_holidays(year: int) -> dict[date, str]:
    """Actual dates plus the observed weekday when a holiday falls on a weekend."""
    easter = _easter(year)
    days = {
        easter - timedelta(days=2): "Good Friday",
        easter + timedelta(days=1): "Easter Monday",
        _monday(year, 6, 1): "King's Birthday",
        _monday(year, 10, 4): "Labour Day",
    }
    if year in MATARIKI:
        days[date(year, *MATARIKI[year])] = "Matariki"
    for month, day, name in ((2, 6, "Waitangi Day"), (4, 25, "Anzac Day")):
        actual = date(year, month, day)
        days[actual] = f"{days[actual]} and {name}" if actual in days else name
        if actual.weekday() >= 5:
            observed = actual + timedelta(days=7 - actual.weekday())
            days[observed] = f"{days[observed]} and {name} (observed)" if observed in days else f"{name} (observed)"
    for month, day, names in ((1, 1, ("New Year's Day", "Day after New Year's Day")), (12, 25, ("Christmas Day", "Boxing Day"))):
        for offset, name in enumerate(names):
            actual = date(year, month, day + offset)
            days[actual] = name
            # Saturday moves to Monday and Sunday to Tuesday, so the pair never collide.
            if actual.weekday() >= 5:
                days[actual + timedelta(days=2)] = f"{name} (observed)"
    return days


def holidays_between(start: date, end: date) -> dict[date, str]:
    found: dict[date, str] = {}
    for year in range(start.year, end.year + 1):
        found.update({day: name for day, name in national_holidays(year).items() if start <= day <= end})
    return dict(sorted(found.items()))
