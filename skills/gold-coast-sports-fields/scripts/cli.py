#!/usr/bin/env python3
"""Read the Gold Coast sports field closure table for personal or educational information."""
import unicodedata
import html
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.goldcoast.qld.gov.au"
URL = ("https://" + HOST + "/Services/Supporting-our-community/Community-group-hub/"
       "Sports-Club-Hub/Sports-field-closures")
OWNER = "Council of the City of Gold Coast"
RIGHTS = "© Copyright, Council of the City of Gold Coast. Personal or educational information only. No commercial use."
AEST = timezone(timedelta(hours=10))
NOTE = ("Council table only. Wet weather advice is a recommendation. Conditions may change. "
        "No live play, match or inspection status. Keep all field exceptions and original wording.")
HIDDEN = re.compile(r"<(?:del|strike|s|template)\b|line-through|display\s*:\s*none|"
                    r"visibility\s*:\s*(?:collapse|hidden)|\s(?:hidden|colspan|rowspan)(?=[\s=/>])", re.I)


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
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split())


def report_time(label, now):
    label = re.sub(r"^(\d{1,2})\.(\d{2})", r"\1:\2", label)
    clock = "%I:%M%p" if ":" in label else "%I%p"
    stamp = datetime.strptime(label, clock + " on %A %d %B %Y").replace(tzinfo=AEST)
    if stamp > now + timedelta(minutes=5):
        raise ValueError("Future report date")
    return stamp


def parse(page, now):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    if (f'<link rel="canonical" href="{URL}"' not in page or "</html>" not in page or "<!--" in page
            or page.count("<table") != 1 or page.count("</table>") != 1
            or re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=|>\s*(?:Load more|Next page)""", page, re.I)):
        raise ValueError("Incomplete, paged or unexpected sports field report")
    # The caption mentions a third column. The actual header and cells determine the schema.
    heading, = re.findall(r"<h2>Sports field closures as of ([^<]+)</h2>\s*<table\b", page)
    stamp = report_time(clean(heading), now)
    (prefix, body), = re.findall(r"(<table\b.*?<tbody\b[^>]*>)(.*?)</tbody>\s*</table>", page, re.S)
    if (HIDDEN.search(prefix) or [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", prefix, re.S)]
            != ["Park", "Status"]):
        raise ValueError("Changed park or status columns")
    items = re.findall(r"<tr\b.*?</tr>", body, re.S)
    if (len(items) != body.count("<tr") or len(items) != body.count("</tr>")
            or re.sub(r"<tr\b.*?</tr>", "", body, flags=re.S).strip()):
        raise ValueError("No verifiable table or broken rows")

    def fields(raw):
        return [clean(v) for v in re.findall(r"<td\b[^>]*>(.*?)</td>", raw, re.S)]

    counts = Counter(cells[0].casefold() for cells in map(fields, items) if cells)
    rows, skipped = [], []
    for pos, raw in enumerate(items, 1):
        cells = fields(raw)
        name = cells[0] if cells else None
        if (len(cells) != 2 or not all(cells) or raw.count("<td") != 2 or raw.count("</td>") != 2
                or HIDDEN.search(raw) or "\ufffd" in unescape(raw)):
            reason = "Missing, hidden or damaged park or status"
        elif counts[name.casefold()] != 1:
            reason = "Repeated park name"
        else:
            rows.append(dict(park=name, council_status=cells[1]))
            continue
        skipped.append(dict(position=pos, park=name, reason=reason))
    if not rows:
        raise ValueError("No readable park status rows")
    warnings = []
    conflict = clean(heading).split()[2].casefold() != stamp.strftime("%A").casefold()
    if conflict:
        warnings.append("Council weekday disagrees with the date. Update time and current conditions unknown.")
    if stamp.date() < now.date():
        warnings.append("Report predates today in Queensland. Current conditions unknown.")
    return rows, dict(latest_data=None if conflict else stamp.isoformat(), printed_update=clean(heading), timezone="AEST (UTC+10)",
                      partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, warnings=warnings,
                      total=len(items), paging_complete=True, note=NOTE)


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=1500000, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() != requested.netloc.lower()
            or landed.path.rstrip("/") != requested.path.rstrip("/") or requested.query != landed.query):
        raise ValueError("Redirect changed the requested page or filters")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--park", help="part of a park or school name")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        term = plain(args.park or "")
        if args.park is not None and not term:
            raise Invalid("Supply nonblank park text")
        source = fetch_page(URL)
        meta = provenance(URL, OWNER, licence=RIGHTS)
        rows, info = parse(source, datetime.now(AEST))
        results = [r for r in rows if term in plain(r["park"])]
        meta.update(**info, returned=len(results))
        if rows and not results:
            return error_envelope(6 if info["partial"] else 2, "No matching park in readable rows.", meta)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Report unavailable. {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify council report. {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], RIGHTS, URL, m["retrieved_at"], m.get("printed_update", ""),
              m.get("warnings") or "", m.get("skipped") or "", file=sys.stderr)
    else:
        print(RIGHTS, URL, "retrieved", m["retrieved_at"])
        print("As of", m["printed_update"], m["timezone"], NOTE)
        print(m["returned"], "of", m["total"], "rows.", *m["warnings"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in data["results"]:
            print(row["park"], row["council_status"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
