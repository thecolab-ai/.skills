"""New Zealand time for the skills, on any computer.

Python reads time zones from the computer. Windows has none that it can use, so there ``ZoneInfo("Pacific/Auckland")``
fails unless the ``tzdata`` package is installed. ``NZ`` is that zone when it is available and the same rules when it is not.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

HOUR = timedelta(hours=1)
STANDARD = timedelta(hours=12)


def _sunday(year: int, month: int, nth: int) -> datetime:
    """The nth Sunday of a month, or the last one when nth is -1."""
    if nth < 0:
        last = datetime(year, month + 1, 1) - timedelta(days=1)
        return last - timedelta(days=(last.weekday() + 1) % 7)
    first = datetime(year, month, 1)
    return first + timedelta(days=(6 - first.weekday()) % 7 + 7 * (nth - 1))


def _summer(year: int) -> tuple[datetime, datetime]:
    """When summer time ends and starts in a year, both in standard time. The rules are right from 1991."""
    end = _sunday(year, 4, 1) if year >= 2008 else _sunday(year, 3, 3)
    start = _sunday(year, 9, -1) if year >= 2007 else _sunday(year, 10, 1)
    return end + 2 * HOUR, start + 2 * HOUR


class NewZealandTime(tzinfo):
    """Pacific/Auckland by rule. Answers as ZoneInfo does, also for the hour that is repeated and the one that is skipped."""

    def dst(self, when: datetime | None) -> timedelta | None:
        if when is None:
            return None
        wall = when.replace(tzinfo=None, fold=0)
        end, start = _summer(wall.year)
        if end <= wall < end + HOUR:  # 2 am to 3 am happens twice; the first is summer time
            summer = not when.fold
        elif start <= wall < start + HOUR:  # 2 am to 3 am does not happen
            summer = bool(when.fold)
        else:
            summer = wall < end or wall >= start
        return HOUR if summer else timedelta(0)

    def utcoffset(self, when: datetime | None) -> timedelta | None:
        summer = self.dst(when)
        return None if summer is None else STANDARD + summer

    def tzname(self, when: datetime | None) -> str | None:
        summer = self.dst(when)
        return None if summer is None else "NZDT" if summer else "NZST"

    def fromutc(self, when: datetime) -> datetime:
        standard = when + STANDARD
        end, start = _summer(standard.year)
        naive = standard.replace(tzinfo=None)
        if naive < end or naive >= start:
            return standard + HOUR
        # The hour after summer time ends is the second 2 am to 3 am.
        return standard.replace(fold=int(naive < end + HOUR))


def new_zealand() -> tzinfo:
    try:
        return ZoneInfo("Pacific/Auckland")
    except ZoneInfoNotFoundError:
        return NewZealandTime()


NZ = new_zealand()


def now() -> datetime:
    return datetime.now(timezone.utc).astimezone(NZ)
