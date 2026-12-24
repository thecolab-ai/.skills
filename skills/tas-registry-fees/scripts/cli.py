#!/usr/bin/env python3
"""Read Tasmanian Births, Deaths and Marriages charges in AUD."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

HOST = "www.justice.tas.gov.au"
URL = "https://" + HOST + "/bdm/fees"
OWNER = "Tasmanian Registry of Births, Deaths and Marriages"
ZONE = "Australia/Hobart"
SECTIONS = {
    "Certificate fees": "Type of Certificate",
    "Registration fees": "Type of Registration",
    "Change and correction fees": "Type of Amendment",
    "Additional postage fees": "Postage type",
}
NOTE = ("Registry prices in AUD. Postage listed separately. Page revision only, "
        "effective dates, processing times and notice visibility unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def read_table(section, table):
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if len(rows) < 2 or len(rows) != table.count("<tr"):
        raise ValueError("Missing or incomplete fee rows")
    headers = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)]
    if headers != [SECTIONS[section], "Description", "Price"]:
        raise ValueError("Unexpected fee columns")
    results = []
    for row in rows[1:]:
        item, description, price = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if (row.count("<td") != 3 or not item or
                not re.fullmatch(r"\$\d+\.\d{2}(?: plus \$\d+\.\d{2}| \(GST inclusive\))?", price)):
            raise ValueError("Incomplete or unexpected fee")
        results.append(dict(section=section, item=item, description=description or None, price=price))
    if len({r["item"] for r in results}) != len(results):
        raise ValueError("Duplicate fee")
    return results


def parse(page, today):
    if ('<h1 class="heading main">Fees</h1>' not in page or "</html>" not in page
            or "\ufffd" in page or empty_page.next_page(page)):
        raise ValueError("Wrong, incomplete or paged fee schedule")
    (content, stamp), = re.findall(
        r'<div class="col-md-8 articleContent">\s*'
        r'<div id="content_container_\d+">(.*?)<span class="updated"><strong>Last updated:</strong> ([^<]+)</span>',
        page, re.S)
    revision = datetime.strptime(stamp, "%d %B %Y").date()
    if revision > today:
        raise ValueError(f"Future fee schedule dated {stamp}")
    parts = re.split(r"<h2\b[^>]*>(.*?)</h2>", content, flags=re.S)
    if parts[1::2] != [*SECTIONS, "Additional years search fees"]:
        raise ValueError("Unexpected fee sections")
    notes = [clean(parts[0])]
    results = []
    for heading, block in zip(SECTIONS, parts[2::2]):
        before, table, after = re.split(r"<table\b[^>]*>(.*?)</table>", block, flags=re.S)
        if clean(before):
            notes.append(clean(before))
        if clean(after):
            raise ValueError("Unexpected note after table")
        results.extend(read_table(heading, table))
    searches = [clean(item) for item in re.split(r"<h3>", parts[-1])[1:]]
    if (len(notes) != 2 or "Registered Post" not in notes[0] or "Express Post" not in notes[1]
            or len(searches) != 2 or not all("$" in note for note in searches)):
        raise ValueError("Missing postage or additional search terms")
    alerts = re.findall(r'<div class="notice-msg">\s*<div id="content_container_\d+">(.*?)</div>', page, re.S)
    if len(alerts) != page.count('class="notice-msg"') or any("<div" in a or not clean(a) for a in alerts):
        raise ValueError("Incomplete embedded notice")
    return results, revision.isoformat(), notes, searches, [clean(a) for a in alerts], (today - revision).days > 366


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="text in section, item or description")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.search) if args.search is not None else None
        if term == "":
            raise Invalid("Supply non-empty search text")
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=900000, same_page=True)
        rows, stamp, notes, searches, alerts, old = parse(page, datetime.now(ZoneInfo(ZONE)).date())
        selected = [r for r in rows if term is None or any(
            term in plain(r[k]) for k in ("section", "item", "description"))]
        if not selected:
            raise Invalid("No matching fee. Omit --search for the full schedule.")
        meta = provenance(URL, OWNER, latest_data=stamp, licence="© Tasmanian Government. Non-commercial with credit.")
        meta.update(currency="AUD", timezone=ZONE, listed=len(rows), returned=len(selected), paging_complete=True,
                    embedded_notices=alerts, postage_notes=notes, additional_years_search=searches, warning=NOTE)
        if old:
            meta["warning"] += " Schedule last updated over 366 days ago."
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        return error_envelope(6, f"Cannot verify source data: {exc}", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["listed"], "updated", m["latest_data"], ZONE, m["warning"])
        for notice in m["embedded_notices"]:
            print("Embedded notice |", notice)
        for row in data["results"]:
            print(row["section"], row["item"], row["price"], row["description"] or "No description", sep=" | ")
        print(*m["postage_notes"], "Additional years search fees", *m["additional_years_search"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
