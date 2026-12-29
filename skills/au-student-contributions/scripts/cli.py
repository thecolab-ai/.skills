#!/usr/bin/env python3
"""Read StudyAssist maximum student contributions per EFTSL."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch
from source_markup import visible_html

# HTML rel is a space-separated list of case-insensitive tokens.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next(?=[\s/>]))""", re.I)
HOST = "www.studyassist.gov.au"
URL = (f"https://{HOST}/financial-and-study-support/commonwealth-supported-places/"
       "student-contribution-amounts")
OWNER = "Australian Government Department of Education"
CREDIT = "© Commonwealth of Australia. CC BY 4.0 with exclusions. Extracted and reformatted."
NOTICE = ("Maximum student contributions for Commonwealth supported places, in AUD per "
          "EFTSL (equivalent full-time student load). Units in a course may have different "
          "classifications. Actual charges and eligibility unknown.")
TABLES = ("standard", "grandfathered")
WITHDRAWN = re.compile(r"<(?:s|strike|del)\b|line-through|\shidden\b|display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)|rowspan|colspan", re.I)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or actual.query):
        raise ValueError("Redirect changed the requested page or parameters")
    return body.decode("utf-8", "replace")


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


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", fragment)).split())


def contribution(row, table):
    match = re.fullmatch(r"<tr\b[^>]*>\s*<th\b[^>]*>Funding cluster ([1-4])</th>\s*"
                         r"<td\b[^>]*>([^<>]+)</td>\s*<td\b[^>]*>\$([1-9]\d{0,2},\d{3})</td>\s*</tr>", row)
    if not match or WITHDRAWN.search(row):
        raise ValueError("Changed or withdrawn field or amount")
    fields = clean(match[2])
    if not fields or "\ufffd" in fields or not fields[0].isalpha() or re.search(r"[*†‡$]", fields):
        raise ValueError("Unclear field or footnote")
    return dict(table=table, cluster=int(match[1]), fields=fields,
                maximum_aud_per_eftsl=int(match[3].replace(",", "")))


def parse(page, today):
    page = visible_html(page, prices=True, retain_hidden=r'<tr\b')
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    if ("<!--" in page or page.count("</html>") != 1 or main.count("<table") != 2 or main.count("</table>") != 2
            or NEXT_LINK.search(page) or re.search(r"pagination|>\s*Load more", page, re.I)):
        raise ValueError("Incomplete or paginated contribution tables")
    stamp, = re.findall(r'class="last-updated">([^<]+)</span>', page)
    updated = datetime.strptime(stamp.strip(), "%d %b %Y").date()
    year, = re.findall(r"<h3>Student contribution amounts from 1 January (\d{4})</h3>", main)
    if (int(year) > today.year + 1 or updated > today
            or updated.year < int(year) - 1):
        raise ValueError("Stale or inconsistent dates")
    standard, special = re.findall(r"(<h3>[^<]+</h3>(?:<p>[^<]+</p>)?<table\b.*?</table>)", main, re.S)
    rule = clean(special.split("<table")[0])
    if not rule.startswith("Continuing students who commenced before 1 January 2021 (Grandfathered students) "):
        raise ValueError("Changed grandfathering heading or missing terms")
    columns = [
        ["Funding Cluster", "Fields", f"{year} maximum student contribution amount (per EFTSL )"],
        ["Funding Cluster", "Part of funding cluster",
         f"The {year} maximum student contribution amount in respect of a grandfathered student (per EFTSL )"],
    ]
    rows, skipped = [], []
    for table, block, expected in zip(TABLES, (standard, special), columns):
        header, start, body = re.split(r"(<tbody\b[^>]*>)", block)
        labels = [clean(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", header, re.S)]
        if (labels != expected or WITHDRAWN.search(header + start) or "<td" in header
                or not re.search(r"</tbody>\s*</table>$", body)):
            raise ValueError("Unexpected columns, amount year or units")
        raw = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
        if (not raw or len(raw) != body.count("<tr") or len(raw) != body.count("</tr>")
                or sum(r.count("<td") for r in raw) != body.count("<td")):
            raise ValueError("Incomplete funding table")
        entries = []
        for pos, row in enumerate(raw, 1):
            try:
                entry = contribution(row, table)
                entries.append((pos, entry))
            except ValueError as exc:
                cell = re.search(r"<td\b[^>]*>(.*?)</td>", row, re.S)
                skipped.append(dict(table=table, position=pos, row=clean(cell[1]) if cell else None, reason=str(exc)))
        counts = Counter(field_text(entry["fields"]) for _, entry in entries)
        for pos, entry in entries:
            if counts[field_text(entry["fields"])] > 1:
                skipped.append(dict(table=table, position=pos, row=entry["fields"], reason="Duplicate field group"))
            else:
                rows.append(entry)
        if not any(item["table"] == table for item in skipped) and {e["cluster"] for _, e in entries} != {1, 2, 3, 4}:
            raise ValueError("Missing funding cluster")
    if not rows:
        raise ValueError("No readable amounts")
    return f"{year}-01-01", updated.isoformat(), rule, rows, skipped


def field_text(value):
    return " ".join(plain(value).replace("&", " and ").split())


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--field", help="Case-insensitive text in published subject groups")
    parser.add_argument("--cluster", choices=("1", "2", "3", "4"))
    parser.add_argument("--table", choices=TABLES)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        term = field_text(args.field)
        if term == "maths":
            term = "mathematics"
        if args.field is not None and not term:
            raise Invalid("Enter nonblank subject text")
        page = fetch_text(URL, allowed_hosts={HOST}, timeout=20, max_bytes=300000)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        effective, updated, rule, rows, skipped = parse(page, today)
        matches = [r for r in rows if term in field_text(r["fields"])
                   and (not args.table or args.table == r["table"])
                   and (not args.cluster or args.cluster == str(r["cluster"]))]
        meta = provenance(URL, OWNER, licence=CREDIT, latest_data=effective)
        meta.update(total=len(rows)+len(skipped), returned=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, notice=NOTICE,
                    page_updated=updated, grandfathering=rule)
        if not matches:
            if skipped:
                return error_envelope(6, "Skipped entries may match the filters.", meta)
            return error_envelope(2, "No matching readable field group", meta)
        if int(effective[:4]) < today.year:
            meta["notice"] += " Stale schedule. Current amounts unknown."
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Cannot fetch StudyAssist. Try an Australian connection. {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify StudyAssist tables ({exc})", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
        if m.get("partial"):
            print("Unknown entries", m["skipped"], file=sys.stderr)
    else:
        print("{licence}\n{source_url}\nFrom {latest_data} | page updated {page_updated} | "
              "retrieved {retrieved_at} | {returned} of {total}".format(**m))
        print(m["notice"])
        print(m["grandfathering"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for r in data["results"]:
            print("{table} | cluster {cluster} | {fields} | maximum AUD {maximum_aud_per_eftsl:,}/EFTSL".format(**r))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
