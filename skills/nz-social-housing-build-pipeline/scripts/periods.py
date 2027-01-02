"""Choosing areas and periods, and saying which periods are missing."""
from __future__ import annotations

import re
import sys
from datetime import date
from pathlib import Path
from typing import Any, Iterable

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nztime  # noqa: E402

from core import fold, refuse, suggestions  # noqa: E402

SUFFIX = re.compile(r" (city|district|territory|region|council)$")


def today() -> date:
    return nztime.now().date()


def month(text: str, option: str) -> str:
    """YYYY-MM, or a year for the whole of it handled by the caller."""
    found = re.fullmatch(r"(\d{4})-(\d{2})", text.strip())
    if not found or not 1 <= int(found[2]) <= 12:
        raise refuse(f"{option} must be a month as YYYY-MM, not '{text}'.")
    return text.strip()


def months_from(start: str, end: str, step: int = 1) -> list[str]:
    """Every step-th month counted back from the end, so quarters stay on the source's own months."""
    first, last = (int(text[:4]) * 12 + int(text[5:7]) - 1 for text in (start, end))
    return [f"{n // 12}-{n % 12 + 1:02d}" for n in range(last, first - 1, -step)][::-1]


def spans(periods: list[str], step: int = 1) -> str:
    """2025-01, 2025-02, 2025-05 as '2025-01 to 2025-02, 2025-05'."""
    runs: list[list[str]] = []
    for period in periods:
        if runs and months_from(runs[-1][-1], period, step)[-2:-1] == [runs[-1][-1]] and len(months_from(runs[-1][-1], period, step)) == 2:
            runs[-1].append(period)
        else:
            runs.append([period])
    return ", ".join(run[0] if len(run) == 1 else f"{run[0]} to {run[-1]}" for run in runs)


def choose_areas(wanted: str, names: Iterable[str], what: str, notes: list[str]) -> list[str]:
    """Areas with this name, with or without District, City or Region.

    "Waikato" finds the region and the district; "Waikato District" finds only the district.
    "Queenstown" is read as Queenstown Lakes District, with a note, because no other name starts with it.
    """
    names = sorted(set(names))
    target = fold(wanted)
    if target in ("nz", "national", "aotearoa", "new zealand"):
        found = [name for name in names if "new zealand" in fold(name)]
    else:
        typed = SUFFIX.search(target)
        found = [name for name in names if fold(name) == target] if typed else []
        if not found:
            for name in names:
                own = SUFFIX.search(fold(name))
                if SUFFIX.sub("", fold(name)) == SUFFIX.sub("", target) and (not typed or not own or own[1] == typed[1]):
                    found.append(name)
    if not found and len(target) >= 6:
        starts = [name for name in names if fold(name).startswith(target + " ")]
        if len(starts) == 1:
            found = starts
            notes.append(f"The source has no '{wanted}', so this is {starts[0]}, the only name that starts with it.")
    if not found:
        listed = f" Choose from: {', '.join(names)}." if len(names) <= 20 else suggestions(wanted, names)
        raise refuse(f"no {what} is named '{wanted}'.{listed}")
    return found


def stale_warning(latest: str, limit_months: int, what: str) -> list[str]:
    """Say so when the newest figures are older than the source's own schedule would leave them."""
    now = today()
    age = (now.year - int(latest[:4])) * 12 + now.month - int(latest[5:7])
    return [f"STALE: the newest {what} are for {latest}, {age} months ago."] if age > limit_months else []


def number(text: str) -> int | float:
    value: Any = float(text)
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError(text)
    return int(value) if value == int(value) else value
