#!/usr/bin/env python3
"""Read NSW all-day solar feed-in benchmarks by Australian financial year."""
import argparse
from collections import Counter
from datetime import datetime
from decimal import Decimal
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.ipart.nsw.gov.au"
URL = f"https://{HOST}/Home/Industries/Energy/Retail-prices/Solar-Energy"
OWNER = "Independent Pricing and Regulatory Tribunal"
LICENCE = "CC BY 3.0 Australia, subject to IPART exceptions"
YEAR = r"20[0-9]{2}-[0-9]{2}"
NUMBER = r"[0-9]{1,3}(?:\.[0-9]{1,4})?"
BAND = rf"({NUMBER})\s*(?:to|[-–])\s*({NUMBER})\s*(c/kWh?)"
SUMMARY = rf"Our all-day solar feed-in benchmark for ({YEAR}) is {BAND}\."
EARLIEST = 2018


def financial_year(start):
    return f"{start}-{(start+1) % 100:02d}"


def normal(text):
    return " ".join(text.split())


class Page(HTMLParser):
    """Read the introduction and the two leading columns of the history table."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.paragraph = self.row = self.cell = None
        self.summaries = []
        self.rows = []
        self.tables = 0
        self.in_table = self.ended = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "next" in (a.get("rel") or "").lower().split():
            raise ValueError("Unexpected pagination")
        hidden = (tag in {"s", "del", "strike", "script", "template", "style", "noscript"} or
                  "hidden" in a or a.get("aria-hidden") == "true" or
                  "hidden" in (a.get("class") or "").split() or
                  re.search(r"display\s*:\s*none|line-through|visibility\s*:\s*hidden",
                            a.get("style") or "", re.I))
        bad = bool(hidden or (self.stack and self.stack[-1][1]))
        if tag not in "area base br col embed hr img input link meta param source track wbr".split():
            self.stack.append((tag, bad))
        if tag == "table":
            self.tables += 1
            self.in_table = True
        if not self.in_table:
            if tag == "p":
                self.paragraph = []
            if self.paragraph is not None and bad:
                self.paragraph.append("�")
        elif tag == "tr":
            if self.row is not None:
                raise ValueError("Incomplete history row")
            self.row, self.bad = [], bad
        elif self.row is not None:
            if tag in ("td", "th"):
                if self.cell is not None:
                    raise ValueError("Unclosed history cell")
                self.cell = []
                if a.get("rowspan", "1") != "1":
                    raise ValueError("Unexpected multi-row cell")
                if len(self.row) < 2 and a.get("colspan", "1") != "1":
                    self.bad = True
            if len(self.row) < 2 and (bad or tag == "br"):
                self.bad = True

    def handle_data(self, text):
        if self.cell is not None:
            self.cell.append(text)
        elif self.paragraph is not None and not (self.stack and self.stack[-1][1]):
            self.paragraph.append(text)

    def handle_endtag(self, tag):
        if tag == "html":
            self.ended = True
        elif tag == "p" and self.paragraph is not None:
            self.summaries.extend(re.findall(SUMMARY, normal("".join(self.paragraph))))
            self.paragraph = None
        elif tag in ("td", "th") and self.cell is not None:
            self.row.append(normal("".join(self.cell)))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.cell is not None:
                raise ValueError("Incomplete history row")
            self.rows.append((self.row, self.bad))
            self.row = None
        elif tag == "table":
            self.in_table = False
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


def parse(text):
    page = Page()
    page.feed(text)
    page.close()
    if (not page.ended or page.tables != 1 or page.in_table or page.row is not None
            or len(page.rows) < 2):
        raise ValueError("Missing or incomplete benchmark history")
    (headers, hidden), *rows = page.rows
    if hidden or headers[:2] != ["Year", "IPART’s all -day benchmark range"]:
        raise ValueError("Changed benchmark columns")
    summary = page.summaries[0] if len(page.summaries) == 1 else None
    counts = Counter(cells[0] for cells, _ in rows if cells)
    results, skipped = [], []
    for pos, (cells, bad) in enumerate(rows, 2):
        year = cells[0] if cells else ""
        band = re.fullmatch(BAND, cells[1]) if len(cells) >= 2 else None
        reason = None
        if bad:
            reason = "Hidden, struck or malformed cells"
        elif not re.fullmatch(YEAR, year) or year != financial_year(int(year[:4])) or counts[year] != 1:
            reason = "Invalid or duplicate year"
        elif not band or Decimal(band[1]) > Decimal(band[2]):
            reason = "Invalid benchmark range"
        elif summary and year == summary[0] and (summary[1:3] != band.groups()[:2] or summary[3] != "c/kWh"):
            reason = "Table disagrees with summary"
        elif band[3] != "c/kWh" and not (summary and year == summary[0]):
            reason = "Unconfirmed table unit"
        if reason:
            skipped.append(dict(row=pos, year=year, reason=reason))
            continue
        start = int(year[:4])
        results.append(dict(year=year, period_start=f"{start}-07-01", period_end=f"{start+1}-06-30",
                            lower=band[1], upper=band[2], unit="c/kWh", published_range=cells[1],
                            unit_source="summary" if band[3] != "c/kWh" else "table",
                            unit_warning=("Table says c/kW. IPART's all-day summary says c/kWh."
                                          if band[3] != "c/kWh" else None)))
    if not results:
        raise ValueError("No verifiable all-day benchmarks")
    return results, skipped, summary[0] if summary else None


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", help="financial year such as 2025-26, default all")
    parser.add_argument("--json", action="store_true", help="JSON output (default)")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.year is not None and (not re.fullmatch(YEAR, args.year)
                                      or args.year != financial_year(int(args.year[:4]))):
            raise Invalid("Use a financial year like 2025-26")
        now = datetime.now(ZoneInfo("Australia/Sydney"))
        current = now.year - (now.month < 7)
        text = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=20, max_bytes=1_000_000)
        rows, skipped, summary = parse(text)
        years = {r["year"] for r in rows}
        last = max(years)
        end = max(current, int(last[:4]), int(summary[:4]) if summary else 0)
        missing = [financial_year(i) for i in range(EARLIEST, end+1) if financial_year(i) not in years]
        matches = [r for r in rows if not args.year or r["year"] == args.year]
        for row in matches:
            row["period"] = ("current" if row["year"] == financial_year(current) else
                             "historical" if int(row["year"][:4]) < current else "future")
        meta.update(retrieved_at=provenance(URL, OWNER)["retrieved_at"], latest_data=last,
                    timezone="Australia/Sydney", currency="AUD", current_year=financial_year(current),
                    stale=last < financial_year(current), missing_years=missing, summary_year=summary,
                    skipped=skipped, skipped_count=len(skipped), total=len(rows)+len(skipped),
                    returned=len(matches), paging_complete=True,
                    partial=bool(skipped or missing or summary != last or any(r["unit_warning"] for r in matches)),
                    attribution=f"© {OWNER} ({last[:4]}). For current information go to https://www.ipart.nsw.gov.au/Home",
                    note="All-day benchmark only. Retailers may offer other prices or no feed-in tariff.")
        if not matches:
            if args.year in missing or any(item["year"] == args.year for item in skipped):
                raise ValueError("Requested benchmark is missing or unverifiable")
            raise Invalid("No matching financial year in the table")
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Sydney time zone data required", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


if __name__ == "__main__":
    output = run(sys.argv[1:])
    print(json.dumps(output, ensure_ascii=False))
    raise SystemExit(output.get("error", {}).get("code", 0))
