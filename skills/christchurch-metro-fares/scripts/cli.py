#!/usr/bin/env python3
"""Read Greater Christchurch Metro's fare and cap tables or a linked fare change notice."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.metroinfo.co.nz"
BASE = f"https://{HOST}"
URL = BASE + "/payments-and-fares/fares/"
OWNER = "Metro Christchurch"
LICENCE = "Metro copyright. Personal, informational and non-commercial use only unless written permission is granted."
ZONE = "Pacific/Auckland"
COLUMNS = {
    "fares": ["Metro fares", "Bus", "Ferry"],
    "caps": ["Fare type", "Bus daily fare cap", "Bus weekly fare cap", "Ferry daily fare cap", "Ferry weekly fare cap"],
    "announced": ["Fare type", "Bus (single zone)", "Bus (two zone)", "Ferry"],
}
GROUPS = {"Standard", "Youth", "Child", "Total Mobility", "Community Services Card"}
WITHDRAWN = re.compile(r"<(?:del|s|strike|template)\b|\shidden\b|aria-hidden=['\"]?true|"
                       r"line-through|display\s*:\s*none|visibility\s*:\s*hidden", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    # The news editor splits individual words across spans.
    text = re.sub(r"</?span\b[^>]*>", "", text)
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split())


def table_rows(raw, kind, skipped):
    # A missing closing tag must not swallow the following row.
    matrix = re.split(r"(?=<tr\b[^>]*>)", raw)[1:]
    if not matrix or len(matrix) != raw.count("<tr") or re.search(r"\srowspan\b", raw, re.I):
        raise ValueError("Incomplete price rows")
    labels = COLUMNS[kind]
    candidates = []
    section_seen = False
    for i, row in enumerate(matrix):
        parts = re.findall(r"<(t[dh])\b([^>]*)>(.*?)</\1>", row, re.S)
        cells = [clean(value) for _, _, value in parts]
        section = kind == "fares" and cells == ["Concession fares"]
        # Only the first cell of the fares table may span columns.
        spans = [(column, value.strip("\"'")) for column, (_, attrs, _) in enumerate(parts)
                 for value in re.findall(r"""\scolspan\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", attrs, re.I)]
        expected = [(0, "4" if section else "2")] if kind == "fares" else []
        layout = (row.count("</tr>") == 1 and len(cells) == len(re.findall(r"<t[dh]\b", row))
                  and spans == expected and not WITHDRAWN.search(row))
        if not i or section:
            if not layout or (not i and cells != labels) or (section and section_seen):
                raise ValueError("Unrecognised fare columns")
            section_seen = section
            continue
        name = cells[0] if cells else ""
        key = plain(name) + " "
        group = next((g for g in GROUPS if key.startswith(plain(g) + " ")), None)
        valid = (layout and len(cells) == len(labels) and "\ufffd" not in row
                 and all(re.fullmatch(r"\$\d+(?:\.\d{2})?", v) for v in cells[1:]))
        candidates.append((i + 1, group, name, cells[1:], valid))
    if kind == "fares" and not section_seen:
        raise ValueError("Missing concession heading")

    # If two rows claim the same fare type, neither price is safe to select.
    counts = Counter(group for _, group, *_ in candidates)
    rows = []
    for number, group, name, prices, valid in candidates:
        if not group or counts[group] != 1 or not valid:
            skipped.append(f"{kind} #{number} {name or '(unnamed)'}")
            continue
        rows.append(dict(table=kind, fare_type=name, prices=dict(zip(labels[1:], prices))))
    if not rows:
        raise ValueError(f"No verifiable {kind} rows")
    if len(candidates) < len(GROUPS):
        missing = sorted(GROUPS - counts.keys())
        if len(missing) == len(GROUPS) - len(candidates):
            skipped.extend(f"{kind} missing {group}" for group in missing)
        else:
            skipped.append(f"{kind} incomplete group list ({', '.join(missing)})")
    return rows


def coverage(skipped):
    return dict(partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))


def has_next(page):
    # HTML link relations are case-insensitive, space-separated tokens.
    relations = re.findall(r"""\srel\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", page, re.I)
    return any("next" in value.strip("\"'").casefold().split() for value in relations)


def check_page(page, count):
    if (page.count("</html>") != 1 or page.count("<table") != count or page.count("</table>") != count
            or "\ufffd" in re.sub(r"<table\b.*?</table>", "", page, flags=re.S)
            or has_next(page)):
        raise ValueError("Incomplete or changed Metro page")


def fares(page, today):
    check_page(page, 2)
    intro, prices, middle, caps, after = re.split(r"<table\b[^>]*>|</table>", page, flags=re.S)
    _, intro = intro.split('<h1 class="page-title">Fares</h1>')
    payment = clean(intro)
    if not all(s in payment for s in ("Motu Move", "Greater Christchurch", "Metrocard and cash", "SuperGold")):
        raise ValueError("Missing payment details")
    free = [clean(s) for s in re.findall(r"<li>(.*?)</li>", middle, re.S)]
    _, conditions = middle.split('id="Fare-caps"')
    cap_rules = clean(conditions.split("</h3>")[1])
    if (len(free) != 3 or not all(free) or len(free) != middle.count("<li")
            or not all(s in " ".join(free) for s in ("Children", "SuperGold", "Weekdays", "Total Mobility"))
            or not all(s in cap_rules for s in ("Monday to Sunday", "same card", "tag on and off"))):
        raise ValueError("Incomplete free travel or cap rules")
    links = re.findall(r'<a [^>]*href="(/news/[a-z0-9-]+/)"[^>]*>(.*?)</a>', intro, re.S)
    notice = {}
    if links or "/news/" in intro or "fare changes" in payment:
        (path, label), = links
        date, = re.findall(r"coming (\d{1,2} [A-Za-z]+ \d{4})", clean(label))
        day = datetime.strptime(date, "%d %B %Y").date()
        if day <= today or not path.endswith("-" + date.lower().replace(" ", "-") + "/"):
            raise ValueError("Fare transition reached or inconsistent. Check the latest Metro tables.")
        notice = dict(url=BASE + path, planned_from=day.isoformat())
    concession_notes = []
    section = re.search(r"<h2[^>]*>[^\n]*Accessing Motu Move concession fares</h2>(.*?)(?:</div>|</html>)",
                        after, re.S)
    if section:
        concession_notes = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", section[1], re.S)
                            if "more than one concession" in plain(clean(p))]
    skipped = []
    rows = table_rows(prices, "fares", skipped) + table_rows(caps, "caps", skipped)
    return rows, dict(**coverage(skipped), concession_notes=concession_notes,
                      payment_notes=payment, free_travel=free, cap_conditions=cap_rules, notice=notice or None,
                      warning="Page update date unknown. Check for changes. No trip totals or eligibility decisions.")


def announced(page, notice, today):
    check_page(page, 1)
    intro, table, after = re.split(r"<table\b[^>]*>|</table>", page, flags=re.S)
    title, = re.findall(r'<h1 class="page-title">(.*?)</h1>', intro, re.S)
    published, = re.findall(r'<p class="news-meta">Published (\d+/\d+/\d+)</p>', intro)
    stamp = datetime.strptime(published, "%d/%m/%Y").date()
    label = datetime.strptime(notice["planned_from"], "%Y-%m-%d").strftime("%d %B %Y").lstrip("0")
    if (stamp > today or not clean(title).endswith("on " + label)
            or "planned to be in place from " + label not in clean(intro)):
        raise ValueError("Unverified fare change dates")
    notes = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", intro + after.split("</article>")[0], re.S)]
    details = [s for s in notes if s.startswith(("Airport bus fares:", "Zoned fares:", "Metro has given SuperGold",
                                                 "From " + label.rsplit(" ", 1)[0], "SuperGold cardholders will"))]
    if len(details) != 5 or not all(s in " ".join(details) for s in ("Airport", "Selwyn", "Waimakariri",
                                                                    "SuperGold", "tag on and off")):
        raise ValueError("Changed airport, zone or SuperGold notes")
    skipped = []
    rows = table_rows(table, "announced", skipped)
    return rows, dict(
        **coverage(skipped), transfer_notes=[s for s in notes if "transfer" in plain(s)],
        latest_data=stamp.isoformat(), notice=notice, announcement_notes=details, fares_url=URL,
        warning="Planned fares only. Implementation, future caps and any unlisted prices unknown.")


def fetch(url):
    body, _, final_url = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=750_000,
                                             expect_json=False)
    if final_url != url:
        raise ValueError("Unexpected redirect on Metro page")
    return body.decode("utf-8", "replace")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=("current", "announced"))
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        today = datetime.now(ZoneInfo(ZONE)).date()
        rows, info = fares(fetch(url), today)
        if args.mode == "announced":
            if not info["notice"]:
                raise Invalid("No matching change notice linked on the fares page")
            url = info["notice"]["url"]
            rows, info = announced(fetch(url), info["notice"], today)
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(info, currency="NZD", timezone=ZONE, total=len(rows), returned=len(rows), paging_complete=True)
        data = result_envelope(rows, meta)
    except (ValueError, KeyError, IndexError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        data = error_envelope(code, f"Fares unknown. {exc}", provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(url, data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, url, "retrieved", meta["retrieved_at"], "| published", meta.get("latest_data", "unknown"))
        status = "partial tables" if meta["partial"] else "complete tables"
        print(meta["total"], "rows |", status, "| NZD |", ZONE, "|", meta["warning"])
        if meta["partial"]:
            print("Skipped", meta["skipped_count"], *meta["skipped"])
        if meta["notice"]:
            print("Planned from", meta["notice"]["planned_from"], meta["notice"]["url"])
        if args.mode == "current":
            print(meta["payment_notes"], *meta["free_travel"], meta["cap_conditions"],
                  *meta["concession_notes"], sep="\n")
        else:
            print(*meta["announcement_notes"], *meta["transfer_notes"], sep="\n")
        for row in rows:
            print(row["table"], row["fare_type"], *(f"{k} {v}" for k, v in row["prices"].items()), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
