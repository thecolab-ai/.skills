"""Find and open MSD's newest statistics workbook of a kind, from the links on its page (stdlib only)."""
from __future__ import annotations

import calendar
import re
from datetime import date
from typing import Any

import msd_workbook as mw
import skill_base as base
from skill_base import SkillError

HOSTS = ("www.msd.govt.nz",)
ROOT = "https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/"
QUARTERLY = ROOT + "benefit/index.html"
MONTHLY = ROOT + "monthly-reporting/"
PUBLISHER = "Ministry of Social Development"
LICENCE = "CC BY 4.0 (https://www.msd.govt.nz/about-msd-and-our-work/tools/copyright-statement.html)"


class Release:
    """One downloaded workbook with the period in its file name."""

    def __init__(self, period: str, url: str, body: bytes):
        self.period, self.url = period, url
        try:
            self.book = mw.Workbook(body)
        except mw.WorkbookError as exc:
            raise SkillError(6, f"The MSD workbook could not be read ({exc}): {url}") from exc

    def tables(self, sheet: str) -> list[mw.Table]:
        try:
            return self.book.tables(sheet)
        except mw.WorkbookError as exc:
            raise SkillError(6, f"The MSD workbook has changed ({exc}): {self.url}") from exc


def newest(page_url: str, stem: str) -> Release:
    """The newest '<stem>...-<month>-<year>.xlsx' linked on the page. File names are never guessed."""
    page = base.fetch_page(page_url, HOSTS)
    found: dict[str, str] = {}
    for node in page.find("a[href]"):
        target = base.absolute(page_url, node.get("href"))
        named = re.search(r"/([^/]+)-([a-z]+)-(20\d\d)\.xlsx$", target, re.I)
        if named and stem in named[1].lower() and (period := mw.parse_period(f"{named[2]} {named[3]}")):
            found[period] = target
    if not found:
        raise SkillError(6, f"No '{stem}' workbook is linked on {page_url}")
    period = max(found, key=mw.period_key)
    return Release(period, found[period], base.fetch(found[period], HOSTS))


def table(tables: list[mw.Table], title: str, corner: str | None = None) -> mw.Table:
    """The one table whose nearest heading holds *title*, and whose label column is headed *corner*."""
    fits = [t for t in tables if t.headings and re.search(title, mw.fold(t.headings[-1])) and (corner is None or mw.fold(t.corner) == corner)]
    if len(fits) != 1:
        raise SkillError(6, f"Expected one MSD table titled {title!r} but found {len(fits)}")
    return fits[0]


def words(period: str) -> str:
    year, month = mw.period_key(period)
    return f"{calendar.month_name[month]} {year}"


def end(period: str) -> str:
    year, month = mw.period_key(period)
    return date(year, month, calendar.monthrange(year, month)[1]).isoformat()


def choose(asked: str | None, trend: bool, periods: list[str], what: str) -> list[str]:
    """The periods to report, oldest first: the newest, the one asked for, or all of them."""
    periods = sorted(set(periods), key=mw.period_key)
    if trend and asked:
        raise SkillError(2, f"Use --trend or --{what}, not both")
    if trend:
        return periods
    if asked is None:
        return periods[-1:]
    period = mw.parse_period(asked)
    if period not in periods:
        raise SkillError(2, f"No {what} {asked!r}. Published: {words(periods[0])} to {words(periods[-1])}")
    return [period]


def number(raw: Any, name: str, where: str, notes: list[str]) -> dict[str, Any]:
    """{name: 5}, or {name: None, name_withheld: why}. An unreadable cell is noted and left out, never guessed."""
    try:
        value, reason = mw.value(raw)
    except mw.WorkbookError:
        notes.append(f"Unreadable figure {base.clean(raw)[:30]!r} left out: {where}")
        value, reason = None, "unreadable"
    if isinstance(value, float):
        value = round(value, 2)
    return {name: value} if reason is None else {name: None, f"{name}_withheld": reason}


def stale(period: str, most_months: int) -> list[str]:
    year, month = mw.period_key(period)
    today = base.today()
    age = (today.year - year) * 12 + today.month - month
    return [f"The newest release found is for {words(period)}, {age} months ago. MSD may have changed its pages"] if age > most_months else []
