#!/usr/bin/env python3
"""Canonical Python CLI for nz-fbt-loan-rates."""
from __future__ import annotations

import argparse
import html
import json
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.ird.govt.nz/employing-staff/deductions-from-other-payments/fringe-benefit-tax/types/low-interest-loans/prescribed-interest-rates"
PUBLISHER = "Inland Revenue"
LICENCE = "Crown copyright, CC BY 4.0"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


NOTICE = ("Prescribed rates for low-interest employee loans. IRD reviews quarterly and can reduce "
          "the rate for the current quarter. Changes since the page update are unknown.")


def normalise(text):
    """Fold typography for comparisons, keeping separators and signs."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub("[‘’‛ʻʼ'\"“”]", "", text)
    return " ".join(re.sub("[‐‑‒–—―−]", "-", text).casefold().split())


def quarter(day):
    return day.year * 4 + (day.month - 1) // 3


def change_rules(page):
    sections = re.findall(r"<h2>([^<]*)</h2>\s*<p>[^<]*</p>\s*<ul>(.*?)</ul>", page, re.S)
    groups = [body for title, body in sections if normalise(html.unescape(title)) == "how rate changes work"]
    if len(groups) != 1:
        raise ValueError("Missing or repeated IRD rate change section")
    items = re.findall(r"<li>(.*?)</li>", groups[0], re.S)
    rules = [" ".join(html.unescape(re.sub(r"<[^>]*>", "", item)).split()) for item in items]
    labels = ("increased rate", "reduced rate")
    if len(rules) != 2 or not all(normalise(rule).startswith(label) for rule, label in zip(rules, labels)):
        raise ValueError("Changed IRD rate change rules")
    return rules


def period(label, first):
    text = normalise(label)
    if re.findall("[0-9]+", text) != re.findall("[0-9]+", label):
        raise ValueError("Malformed date digits")
    if first:
        if not text.startswith("from "):
            raise ValueError("Missing open-ended first row")
        start = datetime.strptime(text[5:], "%d %B %Y").date()
        end = None
    else:
        start, end = [datetime.strptime(s, "%d %B %Y").date() for s in text.split(" to ")]
        if start > end or (end.month, end.day) not in ((3, 31), (6, 30), (9, 30), (12, 31)):
            raise ValueError("Invalid quarter end")
    if start.day != 1 or start.month not in (1, 4, 7, 10):
        raise ValueError("Expected quarter start")
    return start, end


def has_paging(page):
    # A rel attribute may contain several space-separated link types.
    values = re.findall(r"""\brel\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", page, re.I)
    return any({"prev", "next"}.intersection(html.unescape(v.strip("'\"")).lower().split()) for v in values)


def parse_rates(page, today):
    headings = [normalise(html.unescape(t)) for t in re.findall(r"<h2>([^<]*)</h2>", page)]
    if (headings.count("list of prescribed interest rates") != 1 or "</html>" not in page
            or page.count("<table") != 1 or has_paging(page)):
        raise ValueError("Missing or incomplete employee loan rate history")
    stamp, = re.findall(r'<span class="ir-latest-date-value">([^<]+)</span>', page)
    updated = datetime.strptime(stamp.strip(), "%d %b %Y").date()
    if updated > today:
        raise ValueError(f"Future page update {updated}")
    markup, = re.findall(r'<table class="table-ird">.*?</table>', page, re.S)
    markup = re.sub(r"&(nbsp|[nm]dash|[lr]squo|[lr]dquo);", lambda m: html.unescape(m[0]), markup)
    table = ET.fromstring(markup)
    if ([e.tag for e in table] != ["caption", "thead", "tbody"]
            or normalise(table[0].text or "") != "prescribed interest rates" or len(table[1]) != 1
            or [normalise(e.text or "") for e in table.findall("thead/tr/th")] != ["quarter", "rate (%)"]):
        raise ValueError("Changed FBT rate table headings")
    rows, skipped = [], []
    count = len(table[2])
    if count < 13:
        raise ValueError("Truncated IRD history")
    newer = latest = None
    for index, tr in enumerate(table[2]):
        if tr.tag != "tr":
            raise ValueError("Unexpected FBT table layout")
        label = "".join(tr[0].itertext()).strip() if len(tr) else ""
        name = label or f"row {index + 1}"
        if index == 0 and " to " in normalise(label):
            raise ValueError("Missing open-ended first row")
        if index and normalise(label).startswith("from "):
            raise ValueError("Unexpected additional open-ended period")
        try:
            start, end = period(label, index == 0)
        except ValueError:
            skipped.append(name)
            continue
        if index == 0:
            latest = start
            if start < date(2027, 1, 1):
                raise ValueError("Truncated IRD history")
        if index == count - 1 and start != date(2016, 1, 1):
            raise ValueError("Changed start of IRD history")
        if newer:
            position, boundary = newer
            # Each intervening unreadable period needs at least one full quarter.
            span = index - position
            if quarter(boundary) - quarter(end) < span or (span == 1 and end != boundary - timedelta(days=1)):
                raise ValueError("Gap or overlap in FBT periods")
        newer = index, start
        rate = (tr[1].text or "").strip() if len(tr) == 2 else ""
        if any(e.tag != "td" or len(e) for e in tr) or not re.fullmatch(r"[0-9]{1,2}\.[0-9]{2}", rate):
            skipped.append(name)
            continue
        rows.append(dict(period=label, effective_from=start.isoformat(),
                         through=end.isoformat() if end else None, rate_percent=rate))
    if not rows:
        raise ValueError("No readable IRD rate periods")
    return updated, rows, skipped, latest, change_rules(page)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="IRD prescribed employee loan interest rates", allow_abbrev=False)
    parser.add_argument("--on", metavar="YYYY-MM-DD", help="select the published period for an NZ date")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        day = None
        if args.on is not None:
            try:
                args.on = re.sub("[‐‑‒–—―−]", "-", args.on.strip().strip("‘’“”"))
                day = date.fromisoformat(args.on)
                if day.isoformat() != args.on:
                    raise ValueError
            except ValueError:
                raise InputError("Expected --on YYYY-MM-DD") from None
        body, _, final = nzfetch.fetch_bytes(SOURCE_URL, timeout=15, max_bytes=1_000_000,
                                             allowed_hosts={"www.ird.govt.nz"})
        if final.partition("#")[0].removesuffix("/") != SOURCE_URL:
            raise ValueError("Redirect changed the source page")
        page = body.decode("utf-8")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        today = datetime.now(NZ).date()
        updated, rows, skipped, latest, rules = parse_rates(page, today)
        meta.update(latest_data=updated.isoformat(), timezone="Pacific/Auckland", unit="percent",
                    published=len(rows) + len(skipped), paging_complete=True, notice=NOTICE,
                    rate_changes=rules, skipped=len(skipped), skipped_rows=skipped)
        if (today - updated).days > 180:
            meta["notice"] = "Page update over 180 days old. " + NOTICE
        if day:
            if latest and quarter(day) > max(quarter(today), quarter(latest)):
                raise InputError("Cannot project the open-ended rate into unpublished future quarters")
            meta["on"] = day.isoformat()
            rows = [r for r in rows if r["effective_from"] <= args.on and
                    (not r["through"] or args.on <= r["through"])]
            if not rows:
                if skipped and day >= date(2016, 1, 1):
                    raise ValueError(f"Cannot verify {day}. Skipped {len(skipped)} periods: {', '.join(skipped)}")
                raise InputError("Date precedes the published IRD rate history")
        meta["returned"] = len(rows)
        payload = result_envelope(rows, meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        payload = error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                                 f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        payload = error_envelope(6, f"Check IRD FBT table: {exc}", meta)

    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(f"IRD FBT | {len(rows)} of {meta['published']} published periods (NZ dates)")
        print(meta["notice"])
        for rule in meta["rate_changes"]:
            print("-", rule)
        if skipped:
            print(f"Skipped {len(skipped)} periods: {', '.join(skipped)}")
        for row in rows:
            print(f"{row['period']} | {row['rate_percent']}%")
        print(f"{PUBLISHER} ({LICENCE}) {SOURCE_URL}")
        print(f"Updated {updated} | retrieved {meta['retrieved_at']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
