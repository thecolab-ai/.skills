#!/usr/bin/env python3
"""Look up Brisbane City Council tenders under evaluation or signed awards."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.brisbane.qld.gov.au"
URL = ("https://" + HOST + "/business/council-tenders-and-market-led-proposals/current-tenders/"
       "closed-and-awarded-tenders")
OWNER = "Brisbane City Council"
RIGHTS = "© Brisbane City Council 2016. CC BY 4.0 unless otherwise indicated. Filtered and reformatted."
ZONE = "Australia/Brisbane"
HEADINGS = {
    "closed": ["Title", "Details", "Close date"],
    "awarded": ["RFx number/title", "Approval date", "Suppliers who tendered a response",
                "Awarded to", "Estimated/maximum value", "Potential maximum term"],
}
NOTES = {
    "closed": "Closed tenders listed for evaluation. Current evaluation or award outcome unknown.",
    "awarded": ("All displayed award tables, including older entries despite the 12-month description. "
                "Historical coverage incomplete. Values are estimates, maxima or pricing terms, not spend. "
                "AUD assumed, GST basis unknown unless stated."),
}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def search_text(text):
    text = re.sub(r"\b(cw|doc) (?=\d)", r"\1", text)
    return re.sub(r"\band\b", "&", text)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or actual.query != requested.query):
        raise ValueError("Redirect changed the requested source or query")
    return body.decode("utf-8", "replace")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(cell):
    cell = re.sub(r"</p>|</li>|<br\s*/?>", " | ", cell, flags=re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", cell)).split()).strip(" |")


def approval(raw):
    for fmt in ("%B %Y", "%b %Y", "%b-%y", "%B-%y", "%b-%Y", "%B-%Y"):
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m")
        except ValueError:
            continue
    raise ValueError("Unrecognised approval month")


def record(mode, fields, today):
    if not fields[0] or "\ufffd" in "".join(fields):
        raise ValueError("Unreadable entry")
    if mode == "closed":
        title, details, raw = fields
        day = datetime.strptime(raw, "%d %B %Y").date()
        if day > today:
            raise ValueError("Future close date")
        return dict(title=title, details=details or None, closed=day.isoformat())
    title, raw, _, winner, value, term = fields
    month = approval(raw)
    if month > today.strftime("%Y-%m") or not winner:
        raise ValueError("Unverified award")
    return dict(reference_title=title, approval_month=month, awarded_to=winner,
                estimated_maximum_value=value or None, potential_maximum_term=term or None)


def parse(page, mode, today, include_respondents=False):
    page = re.sub(r"<!--.*?-->|<(script|style)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    if ("Closed and awarded tenders" not in page or "</html>" not in page
            or re.search(r"""\brel\s*=\s*['"]?next\b|\bclass\s*=\s*['"][^'"]*\bpagination\b|>\s*Load more""",
                         page, re.I)):
        raise ValueError("Incomplete or paginated tender page")
    closed, awards = page.split("<h2>Awarded contracts</h2>")
    section = closed if mode == "closed" else awards
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", section, re.S)
    if not tables or len(tables) != section.count("<table") or len(tables) != section.count("</table>"):
        raise ValueError("Incomplete tender tables")
    if mode == "awarded" and len(tables) != len(re.findall(r"<h4>(?:<b>)?Awarded ", awards)):
        raise ValueError("Award headings and tables disagree")
    rows, skipped, placeholders, empty_tables = [], [], 0, []
    headers = HEADINGS[mode]
    for index, table in enumerate(tables, 1):
        entries = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
        if (not entries or len(entries) != table.count("<tr") or len(entries) != table.count("</tr>")
                or "rowspan" in table or "colspan" in entries[0]):
            raise ValueError("Changed tender row boundaries")
        names = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", entries[0], re.S)]
        if headers != names:
            raise ValueError("Missing or changed tender columns")
        if len(entries) == 1:
            raise ValueError("Tender table contains only headings")
        # Council marks an empty award period with one row of six N/A cells.
        if (mode == "awarded" and len(entries) == 2 and re.fullmatch(
                r"\s*<tbody>\s*<tr>\s*(?:<th\b[^>]*>.*?</th>\s*){6}</tr>\s*"
                r"<tr>\s*(?:<td>N/A</td>\s*){6}</tr>\s*</tbody>\s*", table, re.S)):
            empty_tables.append(str(index))
            placeholders += 1
            continue
        has_content = False
        for position, entry in enumerate(entries[1:], 1):
            values = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", entry, re.S)]
            placeholder = all(v in ("", "N/A") for v in values)
            if not placeholder:
                has_content = True
            try:
                if "colspan" in entry or len(values) != len(headers) or len(values) != entry.count("<td"):
                    raise ValueError("Wrong number of fields")
                if placeholder:
                    placeholders += 1
                    continue
                row = record(mode, values, today)
                if include_respondents and mode == "awarded":
                    row["respondents"] = values[2] or None
                rows.append(row)
            except ValueError:
                skipped.append(dict(table=index, row=position, title=values[0] if values else None))
        if not has_content:
            raise ValueError("Unverified empty tender period")
    if not rows and len(empty_tables) != len(tables):
        raise ValueError("No verifiable tender records")
    return rows, skipped, placeholders, len(tables), empty_tables


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", choices=HEADINGS)
    parser.add_argument("search", help="part of reference, title, closed tender details or awarded supplier")
    parser.add_argument("--include-respondents", action="store_true",
                        help="also display the response column for matching awards")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        literal = plain(args.search)
        term = search_text(literal)
        if not term:
            raise Invalid("Enter non-blank search text")
        mode = args.section
        if args.include_respondents and mode != "awarded":
            raise Invalid("--include-respondents is only available for awarded contracts")
        page = fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=2_000_000)
        today = today or datetime.now(ZoneInfo(ZONE)).date()
        rows, skipped, placeholders, count, empty_tables = parse(page, mode, today, args.include_respondents)
        fields = ("title", "details") if mode == "closed" else ("reference_title", "awarded_to")

        def matches(value):
            text = plain(value)
            return literal in text or term in search_text(text)

        selected = [r for r in rows if any(matches(r[k]) for k in fields)]
        date_key = "closed" if mode == "closed" else "approval_month"
        latest = max((r[date_key] for r in rows), default=None)
        latest_day = datetime.fromisoformat(latest if mode == "closed" else latest + "-01").date() if latest else None
        note = NOTES[mode] + " Page update date unknown. Dates in Brisbane (AEST)."
        if mode == "awarded":
            note += (" Respondents shown separately. Only Awarded to identifies winners."
                     if args.include_respondents else " Bidders excluded.")
        if latest_day and (today - latest_day).days > 120:
            note += " Latest listed period began over 120 days ago. Directory may be stale."
        meta = provenance(URL, OWNER, licence=RIGHTS, latest_data=latest)
        meta.update(section=mode, total=len(rows) + len(skipped), returned=len(selected), tables=count,
                    placeholders=placeholders, paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, note=note)
        if not rows:
            meta["note"] += " No tenders listed in these tables. Procurement status unknown."
        elif empty_tables:
            meta["note"] += " Council marked award tables " + ", ".join(empty_tables) + " as N/A."
        if rows and not selected:
            return error_envelope(6 if skipped else 2, "No verified match in partial table" if skipped
                                  else "No matching tender in the selected section", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Brisbane time zone", provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Council tenders: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", ""), file=sys.stderr)
    else:
        print(OWNER, RIGHTS, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], m["section"], "records | tables read", m["tables"],
              "| placeholders excluded", m["placeholders"], "| latest", m.get("latest_data", "unknown"))
        print(m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in data["results"]:
            for key, value in row.items():
                print(key.replace("_", " ").capitalize(), value or "unknown", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
