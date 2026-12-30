#!/usr/bin/env python3
"""Read NSW recreational fishing limits with complete shared table groups."""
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
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.dpird.nsw.gov.au"
BASE = "https://www.dpird.nsw.gov.au/fishing/recreational/fishing-rules-and-regs/"
PUBLISHER = "NSW Department of Primary Industries and Regional Development"
CREDIT = "© State of New South Wales. For current information go to www.nsw.gov.au. CC BY 4.0 with exceptions, reformatted."
NOTICE = ("Page dateline only. Effective date and current legal position unknown. "
          "Keep shared rows and all notes together. Limits in shared cells are repeated, not additive. "
          "Blank or dash values do not establish permission. Other closures, protected species, "
          "marine park and local rules may apply.")
SALT = ("Species", "Size limits or legal length (cm)", "Bag limit")
DAM = ("Dam/Weir", "Species permitted")
FRESH = ("Species", "Legal length", "Daily limit", "Possession limit", "Open fishing season")
# Title, published header cells and minimum observed row count for each table.
TABLES = {
    "salt": [("Finfish bag and size limits", SALT, 68),
             ("Invertebrates bag and size limits", SALT, 23),
             ("Baitfish bag limits (excluding charter boat operators)", ("Species", "Bag limit"), 2)],
    "fresh": [("Summary of freshwater fishing rules", FRESH, 16),
              ("Western dams where Silver Perch & Catfish may be taken", DAM, 16),
              ("Eastern dams where Silver Perch & Catfish may be taken", DAM, 3)],
}
MARKERS = {
    "salt": ("Protected and threatened", "* Bag limit", "possession limit is twice",
             "all other saltwater species", "line fishing prohibition", "+ All lobsters"),
    "fresh": ("eastern drainages", "trout spawning streams", "Seasonal fishing closures", "*Note: Catfish"),
}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def local_date():
    return datetime.now(ZoneInfo("Australia/Sydney")).date()


def clean_text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def cell_text(cell):
    lines = "".join(cell.itertext()).splitlines()
    return "\n".join(" ".join(line.split()) for line in lines if line.strip())


# Keep rows joined by a shared limit together even when one member is unreadable.
ROW = re.compile(r"<tr\b[^>]*>.*?</tr>", re.S)
SPAN = re.compile(r"""<td\b[^>]*\srowspan\s*=\s*["']\s*(\d{1,5})\s*["']""", re.I)
UNAVAILABLE = re.compile(
    r"""<(?:strike|s|del)\b|<[^>]*\s(?:hidden\b|aria-hidden\s*=\s*['"]?true\b)"""
    r"""|line-through|display\s*:\s*none|visibility\s*:\s*hidden|\ufffd""", re.I)
# The rel attribute can contain a space-separated list of link types.
NEXT_PAGE = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=\s|["'])|next\b)""", re.I)
PROFILE = re.compile(r"https://www\.dpird\.nsw\.gov\.au/fishing/fish-species/species-list/[\w-]+")
RELATED = re.compile(
    r"https://www\.dpird\.nsw\.gov\.au/fishing/(?:species-protection|recreational/fishing-rules-and-regs/(?:measure|rule-definitions))"
    r"|https://gazette\.nsw\.gov\.au/gazette/\d+/\d+/[\w-]+\.pdf")


def groups(markup, heading, headers, minimum, skipped):
    # Keep paragraph and line breaks inside a cell, e.g. two size bands for tuna.
    markup = re.sub(r"<br\s*/>|</p>", lambda m: "\n" if m[0].startswith("<br") else "\n</p>", markup)
    markup = markup.replace("&nbsp;", " ")
    rows = ROW.findall(markup)
    shell = ROW.sub("<tr/>", markup)
    table = ET.fromstring(shell)
    split = heading == "Finfish bag and size limits"
    if (len(rows) <= minimum or len(rows) != markup.count("<tr") or len(rows) != markup.count("</tr>")
            or clean_text(shell) or UNAVAILABLE.search(shell + rows[0])
            or any(t.tag not in ("table", "thead", "tbody", "tr") for t in table.iter())):
        raise ValueError(f"Short table or unexpected rows in {heading}")
    header = ET.fromstring(rows[0])
    if (tuple(cell_text(c) for c in header) != headers or any(c.tag != "th" for c in header)
            or [c.get("colspan", "1") for c in header] != (["2" if split else "1"] + ["1"] * (len(headers)-1))):
        raise ValueError(f"Unexpected headings in {heading}")
    columns = ("Species group", *headers) if split else headers
    result, block = [], []
    start = end = 1
    for i, raw in enumerate(rows[1:], 1):
        try:
            row = ET.fromstring(raw)
            spans = [cell.get("rowspan", "1") for cell in row]
        except ET.ParseError:
            # Even a damaged row can start a shared limit. Withhold its dependants.
            row = None
            spans = SPAN.findall(html.unescape(raw))
        block.append(row)
        for span in spans:
            try:
                count = int(span)
            except ValueError:
                continue  # read_group rejects the malformed cell.
            if 1 < count <= len(rows):
                end = max(end, i + count - 1)
        if i < end and i < len(rows) - 1:
            continue
        lines = rows[start:i + 1]
        try:
            if any(UNAVAILABLE.search(html.unescape(line)) for line in lines):
                raise ValueError("Missing or withdrawn text in group")
            result.append(read_group(block, heading, columns, split))
        except ValueError as exc:
            for number, line in enumerate(lines, start):
                cells = re.findall(r"<td\b[^>]*>(.*?)</td>", line, re.S)
                label = clean_text(" ".join(cells[:2 if split and number == start else 1]))
                skipped.append(f"{heading} row {number} ({label or 'unknown'}): {exc}")
        start = i + 1
        block = []
    if not result and len(rows) > 2:
        raise ValueError(f"No verifiable groups in {heading}")
    return result


def read_group(block, heading, columns, split):
    pending, group, links = {}, [], {}
    for row in block:
        if row is None:
            raise ValueError("Malformed row in group")
        for link in row.iter("a"):
            url = link.get("href", "")
            if PROFILE.fullmatch(url) and cell_text(link):
                links.setdefault(url, cell_text(link))
        cells = iter(row)
        values, shared = {}, {}
        for col in columns:
            if col in pending:
                index, remaining = pending.pop(col)
                values[col] = group[index][col]
                shared[col] = index + 1
                if remaining > 1:
                    pending[col] = index, remaining - 1
                continue
            cell = next(cells, None)
            if cell is None or cell.tag != "td" or "colspan" in cell.attrib:
                raise ValueError(f"Missing or merged field in {heading}")
            span = int(cell.get("rowspan", "1"))
            if not 1 <= span <= len(block) - len(group):
                raise ValueError("Unexpected row span")
            if span > 1:
                pending[col] = len(group), span - 1
            values[col] = cell_text(cell) or None
        if next(cells, None) is not None:
            raise ValueError(f"Extra field in {heading}")
        # A heading-only Dogfish row precedes the three specific entries.
        if not all(values.values()) and not (
                split and values["Species group"] == values["Species"] == "Dogfish"
                and values[SALT[1]] is None and values[SALT[2]] is None and pending):
            raise ValueError(f"Empty field in {heading}")
        if shared:
            values["shared_from_row"] = shared
        group.append(values)
    if pending:
        raise ValueError("Incomplete group at end of table")
    result = dict(table=heading, rows=group)
    if links:
        result["species_links"] = [dict(label=label, url=url) for url, label in links.items()]
    return result


def parse(page, water, today, skipped=None, related=None):
    if skipped is None:
        skipped = []
    # Keep the wrapper delimiter, ignoring archived rows and notes in comments.
    page = re.sub(r"<!--(?! /.content-wrapper -->).*?-->", "", page, flags=re.S)
    title = f"<h1>{water.title()}water bag and size limits</h1>"
    if (page.count(title) != 1 or "</html>" not in page
            or NEXT_PAGE.search(page)):
        raise ValueError("Wrong, paged or incomplete NSW fishing page")
    stamp, = re.findall(r'<meta name="Dateline" content="([^"]+)"', page)
    date = datetime.strptime(stamp, "%B %Y").date()
    if date > today:
        raise ValueError(f"Future page dateline ({stamp}). Current rules unknown.")
    body, stop, _ = page.split(title)[1].partition('<div class="content-wrapper">')[2].partition("<!-- /.content-wrapper -->")
    tables = re.findall(r"<table\b.*?</table>", body, re.S)
    if not stop or len(tables) != len(TABLES[water]) or len(tables) != page.count("<table"):
        raise ValueError("Missing or extra NSW fishing tables")
    outside = re.sub(r"<table\b.*?</table>", "", body, flags=re.S)
    if UNAVAILABLE.search(html.unescape(outside)):
        raise ValueError("Missing or withdrawn page conditions")
    if related is not None:
        for url, label in re.findall(r'<a href="([^"]+)"[^>]*>(.*?)</a>', outside, re.S):
            if RELATED.fullmatch(url) and clean_text(label):
                related.append(dict(label=clean_text(label), url=url))
    notes, matches, dams = [], [], []
    for table, (heading, headers, minimum) in zip(tables, TABLES[water]):
        before, body = body.split(table, 1)
        if not clean_text(before).endswith(heading):
            raise ValueError("Table order or title changed")
        notes.extend(clean_text(p) for p in re.findall(r"<p\b.*?</p>", before, re.S))
        parsed = groups(table, heading, headers, minimum, skipped)
        if headers == DAM:
            dams.append(dict(table=heading, rows=[r for g in parsed for r in g["rows"]]))
        else:
            matches.extend(parsed)
    notes.extend(clean_text(p) for p in re.findall(r"<p\b.*?</p>", body, re.S))
    notes = list(dict.fromkeys(notes))
    markers = ("Bag limit:", "Possession limit:", "Fish shrinkage:", *MARKERS[water])
    if not all(m.casefold() in " ".join(notes).casefold() for m in markers):
        raise ValueError("Missing table notes or conditions")
    return stamp, matches, notes, dams


def name_matches(row, needle):
    species = plain(row["Species"])
    family = plain(row.get("Species group"))
    if needle in species or needle in family:
        return True
    # Inverted names such as Tuna (Southern Bluefin) and Crayfish, Murray.
    # Work within one printed name, never combine words across different fish.
    for line in row["Species"].splitlines():
        match = re.match(r"^(\w+)\s*[(,]\s*([^(),]+)", plain(line))
        if match:
            name, qualifiers = match.groups()
            for qualifier in qualifiers.split("/"):
                if needle in (f"{qualifier.strip()} {name}", f"{name} {qualifier.strip()}"):
                    return True
    # Dogfish members are printed without the family name.
    return family == "dogfish" and needle == f"{species} {family}"


def select(groups_all, needle):
    selected = []
    for group in groups_all:
        if any(name_matches(row, needle) for row in group["rows"]):
            selected.append(group)
            continue
        # Some names appear only in conditions, e.g. silver trevally or hammerheads.
        for key in SALT[1:]:
            if any(limit_matches(row, key, needle) for row in group["rows"]):
                selected.append(dict(group, matched_in=key))
                break
    return selected


def limit_matches(row, key, needle):
    value = plain(row.get(key))
    if needle in value:
        return True
    # Whiting has its qualifier in the size cell, printed as "(sand only)".
    qualifier = re.match(r"\((\w+) only\)", value)
    return bool(qualifier and needle == f"{qualifier[1]} {plain(row['Species'])}")


def lookup(water, species):
    needle = plain(species)
    if not needle or not any(c.isalpha() for c in needle):
        raise InputError("Supply species name text")
    url = BASE + water + "water-bag-and-size-limits"
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.query
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")):
        raise ValueError("Unexpected redirect away from the requested source")
    page = body.decode("utf-8")
    today = local_date()
    skipped, related = [], []
    stamp, groups_all, notes, dams = parse(page, water, today, skipped, related)
    selected = select(groups_all, needle)
    meta = provenance(url, PUBLISHER, licence=CREDIT, latest_data=stamp)
    meta.update(total_groups=len(groups_all), returned=len(selected), paging_complete=True,
                date_basis="Page dateline only", notice=NOTICE, notes=notes, related=related,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
    if not selected:
        if skipped:
            return error_envelope(6, "No verified match in partial tables. Limits unknown.", meta)
        raise InputError("No matching species text. Try a shorter name or the other water type. Limits unknown.")
    date = datetime.strptime(stamp, "%B %Y")
    if (today.year - date.year) * 12 + today.month - date.month > 12:
        meta["notice"] += " Page over 12 months old. Rules may have changed."
    if dams and any("listed dams" in value.casefold()
                    for g in selected for row in g["rows"]
                    for value in row.values() if isinstance(value, str)):
        meta["listed_dams"] = dams
    return result_envelope(selected, meta)


def display(data):
    meta = data["meta"]
    print(f"NSW | {meta['returned']}/{meta['total_groups']} groups | page dateline {meta['latest_data']}")
    print(f"{meta['source_url']} | retrieved {meta['retrieved_at']}")
    print(CREDIT, meta["notice"], sep="\n")
    if meta["partial"]:
        print("Partial. Skipped", meta["skipped_count"], "rows")
        print(*meta["skipped"], sep="\n")
    for group in data["results"] + meta.get("listed_dams", []):
        print("\n" + group["table"])
        if "matched_in" in group:
            print("Search matched limit text only in", group["matched_in"])
        for i, row in enumerate(group["rows"], 1):
            print(f"Row {i}")
            for key, value in row.items():
                if key != "shared_from_row":
                    ref = row.get("shared_from_row", {}).get(key)
                    suffix = f" (shared with row {ref})" if ref else ""
                    print(f"  {key}{suffix}: {value or 'unknown'}")
        for link in group.get("species_links", []):
            print(link["label"], link["url"])
    print("\nPage notes", *meta["notes"], sep="\n")
    for link in meta["related"]:
        print(link["label"], link["url"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("water", choices=TABLES)
    parser.add_argument("species", help="species, group or saltwater limit text")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.water, args.species)
    except (ValueError, ET.ParseError, nzfetch.FetchError, ZoneInfoNotFoundError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        if "--json" in argv:
            print(json.dumps(error_envelope(code, str(exc), provenance(BASE, PUBLISHER, licence=CREDIT),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"NSW fishing limits: {exc}", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *data["meta"]["skipped"], sep="\n", file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
