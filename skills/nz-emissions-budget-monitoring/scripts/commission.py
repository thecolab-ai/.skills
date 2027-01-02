"""Finds the Climate Change Commission's newest report pages and the workbooks they link to."""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urljoin

from common import SourceError, fetch, plain, tidy
from xlsx import Workbook

HOST = "www.climatecommission.govt.nz"
MONITORING = "https://www.climatecommission.govt.nz/upcoming-work/emissions-reduction-monitoring-reports/"
LINK = re.compile(r'<a\b[^>]*?\bhref="([^"]+)"[^>]*>(.*?)</a>', re.S | re.I)


@dataclass
class Report:
    """One published report, and the data file it links to."""
    page: str
    title: str
    published: str | None
    workbook: str
    notes: list[str] = field(default_factory=list)

    def about(self) -> dict:
        return {"report_title": self.title, "report_url": self.page, "report_published": self.published}


def page(url: str) -> tuple[list[tuple[str, str]], str | None]:
    """Every link on a Commission page as (address, text), and the date shown under its title."""
    source = fetch(url, {HOST}, 3_000_000)[0].decode("utf-8", "replace")
    links = [(urljoin(url, html.unescape(href)), tidy(html.unescape(re.sub(r"<[^>]+>", " ", text)))) for href, text in LINK.findall(source)]
    if not links:
        raise SourceError(f"no links could be read on {url}")
    shown = re.search(r'class="hero__date"[^>]*>\s*([^<]+?)\s*<', source)
    try:
        published = datetime.strptime(tidy(shown[1]), "%d %B %Y").date().isoformat() if shown else None
    except ValueError:
        published = None
    return links, published


def editions(index: str, title: str) -> list[tuple[int, str, str]]:
    """Reports listed on an index page as (year, address, title), newest first. `title` captures the year."""
    found = {}
    for href, text in page(index)[0]:
        year = re.search(title, plain(text))
        if year and "/reports-and-evidence/publications/" in href:
            found[int(year[1])] = (int(year[1]), href.partition("#")[0], text)
    if not found:
        raise SourceError(f"no reports are listed on {index}")
    return sorted(found.values(), reverse=True)


def reports(index: str, title: str, wanted: str, unwanted: str = r"(?!)"):
    """Yield up to three reports, newest first, that link to an XLSX file whose link text matches `wanted`."""
    listed, notes = editions(index, title), []
    for _, address, name in listed[:3]:
        links, published = page(address)
        for href, text in links:
            if re.search(r"\.xlsx$", href, re.I) and href.startswith(f"https://{HOST}/") and re.search(wanted, plain(text)) and not re.search(unwanted, plain(text)):
                yield Report(address, name, published, href, list(notes))
                break
        else:
            notes.append(f"The newer report {name!r} does not link to the expected data file.")


def workbook(address: str, max_bytes: int = 20_000_000) -> tuple[Workbook, str]:
    """An opened workbook, and when it was fetched."""
    body, retrieved_at = fetch(address, {HOST}, max_bytes, timeout=60)
    return Workbook(body), retrieved_at


def monitoring_workbook() -> tuple[Report, Workbook, str]:
    """The newest emissions reduction monitoring report's 'figures and data' workbook."""
    for report in reports(MONITORING, r"^(\d{4}) monitoring report: emissions reduction", r"figures and data"):
        book, retrieved_at = workbook(report.workbook)
        return report, book, retrieved_at
    raise SourceError(f"none of the newest three reports listed on {MONITORING} links to a 'figures and data' workbook")
