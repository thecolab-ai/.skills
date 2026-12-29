#!/usr/bin/env python3
"""Read dated ACT City Services swimming and boating labels and the separate dog area table."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

# rel can contain several space-separated tokens. Some pagers only number their links.
PAGING = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next\b|[?&](?:amp;)?page=""", re.I)

HOST = "www.cityservices.act.gov.au"
URL = "https://www.cityservices.act.gov.au/public-land/public-spaces-and-facilities/waterways/water_quality_in_our_lakes_and_ponds"
OWNER = "ACT Government, City Services"
LICENCE = "© ACT Government. Personal or internal non-commercial use in unaltered form only. Other use requires permission."
DOG = "Dog swimming areas"
GROUPS = {"Lake Ginninderra", "Lake Tuggeranong", "Molonglo River", "Murrumbidgee River",
          "Paddys River", "Cotter River", DOG}
WARNING = ("Published labels only. Present conditions unknown. Check current signs and ACT alerts. "
           "Lake Burley Griffin excluded. The dog table is undated and human tests do not assess pet risk.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(cell):
    return " ".join(html.unescape(" ".join(cell.itertext())).split())


def site_links(cell):
    links = {"map_url": None, "site_url": None}
    for anchor in cell.iter("a"):
        url = html.unescape(anchor.get("href", ""))
        try:
            parts = urlsplit(url)
        except ValueError:
            continue
        if parts.scheme != "https" or any(c.isspace() for c in url):
            continue
        if clean(anchor).casefold() == "view map":
            if parts.netloc in {"www.google.com", "goo.gl"} and parts.path.startswith("/maps/"):
                links["map_url"] = url
        elif parts.netloc == "www.parks.act.gov.au" and parts.path.startswith("/find-a-nature-park/"):
            links["site_url"] = url
    return links


def isolate_row(match):
    """Keep only the site for skip reporting if a bounded row has broken markup."""
    row = match[0]
    try:
        ET.fromstring(row)
    except ET.ParseError:
        if row.count("<tr") != 1 or "<th" in row:
            raise
        first = re.search(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        name = re.sub("<[^>]+>", " ", first[1]) if first else ""
        # Undo read_table's XML escaping before escaping the recovered text.
        return f"<tr><td>{html.escape(html.unescape(name))}</td></tr>"
    return row


def read_table(raw, group, stamp, stale):
    xml = raw.replace("&", "&amp;").replace("<br>", "<br/>")
    try:
        table = ET.fromstring(xml)
    except ET.ParseError:
        table = ET.fromstring(re.sub(r"<tr\b.*?</tr>", isolate_row, xml, flags=re.S))
    columns = ["Dog swimming"] if group == DOG else ["Primary contact (Swimming)", "Secondary contact (Boating)"]
    lines = []
    for section in table:
        if section.tag == "tr":
            lines.append(section)
        elif section.tag in ("thead", "tbody", "tfoot") and all(row.tag == "tr" for row in section):
            lines.extend(section)
        else:
            raise ValueError(f"Unexpected water table layout for {group}")
    if not lines or [clean(c) for c in lines[0]] != ["Recreational area", *columns]:
        raise ValueError(f"Empty or changed columns for {group}")
    if len(lines) == 1 and (clean(table) != clean(lines[0]) or table.findall(".//td")):
        raise ValueError("Unexpected content in empty table")
    rows, skipped = [], []
    for pos, line in enumerate(lines[1:], 1):
        site = re.sub(r"\s*\(\s*view map\s*\)$", "", clean(line[0])) if len(line) else ""
        if (not site or [e.tag for e in line] != ["td"] * (len(columns) + 1)
                or any(c.get("rowspan", "1") != "1" or c.get("colspan", "1") != "1" for c in line)):
            skipped.append(dict(group=group, site=site or None, position=pos))
            continue
        labels = {key: clean(cell) or None for key, cell in zip(columns, line[1:])}
        rows.append(dict(group=group, site=site, labels=labels, source_date=None if group == DOG else stamp,
                         stale=None if group == DOG else stale, **site_links(line[0])))
    return rows, skipped


def parse(page, today):
    page = visible_html(page)
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    sections = re.findall(r"<h2>Current water quality status</h2>(.*?)<h2>How we monitor water quality</h2>", page, re.S)
    if len(sections) != 1 or "</html>" not in page:
        raise ValueError("Missing or incomplete water quality section")
    part = sections[0]
    stamps = re.findall(r"Last updated:\s*<strong>([^<]+)</strong>", part)
    if len(stamps) != 1:
        raise ValueError("Missing or ambiguous status update date")
    day = datetime.strptime(stamps[0], "%d %B %Y").date()
    if day > today:
        raise ValueError("Future date on water quality report")
    stale = (today - day).days > 7
    chunks = re.split(r"<h[23]\b[^>]*>(.*?)</h[23]>", part, flags=re.S)
    if PAGING.search(page):
        raise ValueError("Paginated report")
    rows, skipped, seen, empty = [], [], set(), []
    for title, block in zip(chunks[1::2], chunks[2::2]):
        group = html.unescape(title).strip()
        tables = re.findall(r"<table\b.*?</table>", block, re.S)
        if group == "Lake Burley Griffin" and not tables:
            continue
        if group not in GROUPS or group in seen or len(tables) != 1:
            raise ValueError(f"Unexpected or missing water table for {group}")
        seen.add(group)
        entries, bad = read_table(tables[0], group, day.isoformat(), stale)
        if not entries and not bad:
            if re.search(r"unavailable|unable to load|access denied|maintenance", page, re.I):
                raise ValueError("Unavailable water report")
            empty.append(group)
        rows.extend(entries)
        skipped.extend(bad)
    if seen != GROUPS or part.count("<table") != len(seen):
        raise ValueError("Incomplete set of ACT tables")
    return rows, skipped, day.isoformat(), stale, empty


def fetch_page():
    body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=15, max_bytes=1_000_000)
    expected, actual = urlsplit(URL), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.query
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")):
        raise ValueError("Unexpected redirect away from the requested source")
    return body.decode("utf-8")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="Case-insensitive waterway or site name fragment")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        literal = plain(args.search)
        # A punctuation-only fragment must not become a match for every site.
        query = plain((args.search or "").replace(",", " ")) or literal
        if args.search is not None and not query:
            raise InputError("Supply a nonempty site name")
        page = fetch_page()
        rows, skipped, stamp, stale, empty = parse(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        selected = [r for r in rows if query in plain(r["group"]) or literal in plain(r["site"])
                    or query in plain(r["site"].replace(",", " "))]
        if not selected and skipped:
            raise ValueError("No verified match in incomplete tables")
        if not selected and rows and not any(query in plain(group) for group in empty):
            raise InputError("No matching verified site. " + WARNING)
        unknown = [{"site": r["site"], "column": c} for r in rows for c, v in r["labels"].items() if v is None]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(total=len(rows) + len(skipped), matched=len(selected), paging_complete=True,
                    partial=bool(skipped or unknown or empty), skipped_count=len(skipped), skipped=skipped, unknown=unknown,
                    stale=stale, notice=("Historical report, over seven days old. " if stale else "") + WARNING)
        if empty:
            meta["notice"] += " No sites listed for " + ", ".join(empty) + ". Water quality unknown."
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify ACT water tables: {exc}", provenance(URL, OWNER))


def main():
    data = run(sys.argv[1:])
    meta = data["meta"]
    if "--json" in sys.argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(meta["notice"])
        print("Human contact report", meta["latest_data"], "—", meta["matched"], "of", meta["total"], "sites (one page)")
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], meta["skipped"], "Missing labels:", meta["unknown"])
        for r in data["results"]:
            print(r["group"], "—", r["site"], "—", r["source_date"] or "date unknown")
            for key, value in r["labels"].items():
                print(" ", key, "—", value or "unknown")
            for key in ("site_url", "map_url"):
                if r[key]:
                    print(" ", r[key])
        print(URL, "retrieved", meta["retrieved_at"], LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
