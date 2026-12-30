#!/usr/bin/env python3
"""Find Ara programme pages or read fees and published intake cards for one."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.ara.ac.nz"
INDEX = "https://www.ara.ac.nz/sitemap.xml"
PREFIX = "https://www.ara.ac.nz/products/programme/"
OWNER = "Ara Institute of Canterbury"
NOTE = ("NZD assumed. Keep fee years, validity and units separate from intake dates. "
        "Unlisted fees, other costs and intakes are unknown. Dates are as listed in New Zealand. "
        "No confirmation of open places. Check the programme page for separate application notices.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def unavailable(fragment):
    """Check individual fields before removing markup, including explicit inline hiding."""
    return re.search(r"""<(?:del|s|strike)\b|<[^>]*(?:\shidden\b|aria-hidden\s*=\s*['"]?true|"""
                     r"""line-through|display\s*:\s*none|visibility\s*:\s*hidden)""", fragment, re.I)


def catalogue(xml):
    root = ET.fromstring(xml)
    # Inherit the XML namespace from the document, without resolving it.
    ns = root.tag.removesuffix("urlset")
    if root.tag != ns + "urlset" or len(root.findall(ns + "url")) != len(root):
        raise ValueError("Unexpected sitemap layout")
    by_slug, skipped, rejected = {}, [], set()
    for i, node in enumerate(root, 1):
        url = node.findtext(ns + "loc") or ""
        if not url or ("/products/programme/" in url and not url.startswith(PREFIX)):
            skipped.append(f"Unexpected sitemap URL at entry {i}")
            continue
        if not url.startswith(PREFIX) or url == PREFIX:
            continue
        slug = url[len(PREFIX):].removesuffix("/")
        if not re.fullmatch("[a-z0-9-]+", slug):
            skipped.append(f"Unexpected programme path at entry {i}")
            rejected.add(slug.lower())
            continue
        by_slug.setdefault(slug, []).append((i, dict(slug=slug, url=url, sitemap_modified=node.findtext(ns + "lastmod"))))
    entries = []
    for slug, group in by_slug.items():
        if len(group) > 1:
            rejected.add(slug)
            skipped.extend(f"Repeated {slug} at entry {i}" for i, _ in group)
        else:
            entries.append(group[0][1])
    if not entries:
        raise ValueError("No verifiable programme links")
    return entries, skipped, rejected


INFO_LABELS = ("Type", "Code", "Credits", "Level", "Available Part time", "Next starts",
               "Application close date", "International application close date")


def fees(body, problems, skipped):
    # The mobile and desktop layouts can repeat the same year.
    schedules = []
    blocks = re.findall(r'(<section [^>]*data-blk="KeyDetailsBlock"[^>]*>)(.*?)</section>', body, re.S)
    if len(blocks) != body.count('class="keyDetailsBlock-title"'):
        problems.append("Fee headings and blocks differ")
    for i, (opening, block) in enumerate(blocks, 1):
        try:
            title, = re.findall(r"<h4\b[^>]*>.*?</h4>", block, re.S)
            match = re.fullmatch(r"Fees for (\d{4})", clean(title))
            # Use label boundaries so changes to the layout class cannot
            # discard a schedule. Keep the row tag for visibility checks.
            # A standard wrapper with a missing label still counts as a row.
            labels = list(re.finditer(r'(?:<div\b[^>]*>\s*)?(<div class="label font-weight-bold"[^>]*>.*?</div>)'
                                      r'|<div\b[^>]*class="d-flex mb-1"[^>]*>',
                                      block, re.S))
            if not match or unavailable(opening) or unavailable(title) or not labels:
                raise ValueError
            year = match[1]
            fields = {}
            for j, label in enumerate(labels, 1):
                end = labels[j].start() if j < len(labels) else len(block)
                amount = re.match(r'\s*(<div class="text text-left"[^>]*>.*?</div>)',
                                  block[label.end():end], re.S)
                key = clean(label[1] or "")
                if not amount or not key or key in fields or unavailable(label[0]) or "�" in key:
                    skipped.append(f"{year} fee block {i} row {j} {key}".strip())
                    continue
                value = clean(amount[1])
                if not value or unavailable(amount[1]) or value.upper() == "NULL" or "�" in value:
                    problems.append(f"{year} {key} unknown")
                    value = None
                fields[key] = value
            if len(labels) != block.count('class="label ') or len(labels) != block.count('class="text '):
                problems.append(f"Incomplete fee rows in block {i}")
            if not fields:
                continue
            schedule = dict(year=year, fields=fields)
            if schedule not in schedules:
                if any(entry["year"] == year for entry in schedules):
                    problems.append(f"Conflicting fee blocks for {year}")
                schedules.append(schedule)
        except ValueError:
            skipped.append(f"Unreadable fee block {i}")
    if not schedules:
        problems.append("No readable annual fee blocks")
    return schedules


def intakes(body, problems, skipped):
    sections = re.findall(r'<section [^>]*data-blk="ProgramIntakeListBlock"[^>]*>(.*?)</section>', body, re.S)
    if not sections and "ProgramIntakeListBlock" not in body:
        problems.append("Missing intake section. Intakes unknown.")
        return None
    if len(sections) != 1:
        raise ValueError("Incomplete or repeated intake section")
    choices, *cards = sections[0].split('class="border-bottom programIntakeListBlock-list-item"')
    campuses = {}
    for code, text in re.findall(r'<option value="([^"]+)"[^>]*>(.*?)</option>', choices, re.S):
        campuses[code] = clean(text) if code not in campuses else None
    results = []
    for i, card in enumerate(cards, 1):
        title = ""
        try:
            title, = re.findall(r'<div class="programIntakeListBlock-title">(.*?)</div>', card, re.S)
            start, = re.findall(r"<div>Start date:(.*?)</div>", card, re.S)
            if unavailable('<div class="item"' + card.partition("<a ")[0]) or not clean(title) or "�" in title:
                raise ValueError
            stamp = datetime.strptime(clean(start), "%d %B %Y").date().isoformat()
            tag = re.search(r'data-tag="([^"]+)"', card.split(">", 1)[0])
            campus = campuses.get(tag[1]) if tag else None
            if not campus or "�" in campus:
                problems.append(f"Campus unknown on intake {i}")
                campus = None
            results.append(dict(label=clean(title), start_date=stamp, campus=campus))
        except ValueError:
            skipped.append(f"Unreadable intake {i} {clean(title)}".strip())
    if not results:
        # The live joinery page contains just this link, without a campus selector.
        if re.fullmatch(r'\s*<!-- toggle button -->\s*<a href="/forms/request-information/" '
                        r'class="btn btn-primary btn-lg btn-block mb-2 border-bottom" '
                        r'data-type="link">Enquire Now</a>\s*', sections[0]):
            return []
        if cards:
            problems.append("No readable intake dates. Intakes unknown.")
            return None
        if campuses and sections[0].strip().endswith("</select>"):
            problems.append("Campus selector without intake cards. Intakes unknown.")
            return None
        raise ValueError("No verifiable intake cards or enquiry-only section")
    if len(cards) != sections[0].count("programIntakeListBlock-list-item"):
        problems.append("Intake list absent or incomplete")
    return results


def detail(page, entry):
    if "</html>" not in page or re.search(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next\b""", page, re.I):
        raise ValueError("Incomplete programme page")
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    if not canonical.startswith(PREFIX) or not re.fullmatch("[a-z0-9-]+/?", canonical[len(PREFIX):]):
        raise ValueError("Unexpected programme URL")
    body = re.sub(r"<script\b.*?</script>", "", page, flags=re.S)
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", body, re.S)
    tables = re.findall(r'<section [^>]*data-blk="SimpleTableBlock"[^>]*>(.*?)</section>', body, re.S)
    info, = [table for table in tables if clean(table).startswith("Information ")]
    fields = {}
    problems, skipped = [], []
    for i, tr in enumerate(re.findall(r"<tr\b[^>]*>.*?</tr>", info, re.S)[1:], 1):
        cells = [clean(cell) for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S)]
        if len(cells) != 2 or unavailable(tr) or not cells[0] or cells[0] in fields or "�" in tr:
            skipped.append(f"Unreadable or repeated information row {i} {cells[0] if cells else ''}".strip())
            continue
        fields[cells[0]] = cells[1] if cells[1].upper() != "NULL" and cells[1] else None
    reference = fields.get("Reference")
    if (not clean(title) or unavailable(title) or "�" in title or not reference
            or not canonical.startswith(PREFIX + reference.lower() + "-")):
        raise ValueError("Unknown programme reference or title")
    if canonical.rstrip("/") != entry["url"].rstrip("/"):
        if not same_programme(entry["url"], canonical):
            raise ValueError("Sitemap and canonical programme disagree")
        problems.append("Sitemap link resolves to a different canonical URL. Verify the programme title.")
    schedules, cards = fees(body, problems, skipped), intakes(body, problems, skipped)
    if cards is None:
        if not schedules:
            raise ValueError("No verifiable fees or intake information")
        cards = []
    years = {f["year"] for f in schedules}
    now = datetime.now(NZ).date()
    if years and max(years) < str(now.year):
        problems.append("Only past fee years listed")
    if any(c["start_date"] < now.isoformat() for c in cards):
        problems.append("Includes past intake dates")
    for year in sorted({c["start_date"][:4] for c in cards} - years):
        problems.append(f"No fee block for intake year {year}")
    return dict(**entry, canonical=canonical, title=clean(title), reference=reference,
                additional_equipment_fees=fields.get("Additional Equipment/Fees"),
                information={k: fields[k] for k in INFO_LABELS if k in fields},
                skipped=skipped, skipped_count=len(skipped),
                fees=schedules, intakes=cards), list(dict.fromkeys(problems + skipped))


def same_programme(requested, target):
    # A renamed slug can retain the programme reference. The sitemap also
    # publishes a descriptive alias without a reference for digital media.
    if not requested.startswith(PREFIX) or not target.startswith(PREFIX):
        return False
    if not re.fullmatch("[a-z0-9-]+/?", target[len(PREFIX):]):
        return False
    slug = requested[len(PREFIX):].rstrip("/")
    ref = re.match(r"[a-z]+[0-9]+-[a-z]+-", slug)
    if ref:
        return target.startswith(PREFIX + ref[0])
    return (slug == "certificate-in-digital-media-and-design"
            and target.startswith(PREFIX + "nz2629-dmde-"))


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=18, max_bytes=2000000,
                                        expect_json=False)
    parts = urlsplit(final)
    target = f"{parts.scheme}://{parts.hostname}" + unquote(parts.path)
    if parts.query or (target.removesuffix("/") != url.removesuffix("/") and not same_programme(url, target)):
        raise ValueError("Unexpected sitemap or programme redirect")
    return raw.decode("utf-8")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--search", help="words in sitemap URL slugs")
    mode.add_argument("--programme", help="one Ara programme URL, slug or unique slug prefix")
    parser.add_argument("--json", action="store_true")
    meta = provenance(INDEX, OWNER)
    try:
        args = parser.parse_args(argv)
        tokens = re.findall("[a-z0-9]+", plain(args.search))
        requested = (args.programme or "").strip()
        slug = requested.removeprefix(PREFIX).removesuffix("/")
        prefix = slug.lower() if re.fullmatch("[a-zA-Z0-9-]+", slug) else plain(slug).replace(" ", "-")
        if (args.search is not None and not tokens) or (args.programme is not None and not re.fullmatch("[a-z0-9-]+", prefix)):
            raise Invalid("Use nonblank URL words or a programme slug")
        entries, skipped, rejected = catalogue(fetch(INDEX))
        coverage = dict(skipped_count=len(skipped), skipped=skipped)
        meta.update(**coverage, partial=bool(skipped), issues=[])
        if prefix and any(slug.startswith(prefix) for slug in rejected):
            raise ValueError("Programme prefix includes a skipped path. Verify the full slug.")
        selected = [e for e in entries if e["slug"].startswith(prefix) and all(t in plain(e["slug"]) for t in tokens)]
        if requested.startswith(PREFIX):
            selected = [e for e in selected if e["slug"] == prefix]
        if not selected:
            if skipped:
                raise ValueError("No verified match in incomplete sitemap")
            raise Invalid("No matching programme link in the sitemap")
        if not prefix:
            meta.update(total=len(entries), returned=len(selected), paging_complete=True,
                        notice="Sitemap links only. Modification dates refer to pages, not fee years or open intakes.")
            return result_envelope(selected, meta)
        if len(selected) != 1:
            raise Invalid("Multiple programme links. Use --search and choose a longer slug.")
        entry, = selected
        meta = provenance(entry["url"], OWNER)
        row, issues = detail(fetch(entry["url"]), entry)
        meta = provenance(row["canonical"], OWNER)
        meta.update(total=1, returned=1, paging_complete=True, partial=bool(issues or skipped), issues=issues, **coverage,
                    fee_blocks=len(row["fees"]), intake_cards=len(row["intakes"]), notice=NOTE)
        if not row["intakes"] and not any("intake" in issue.lower() for issue in issues):
            meta["notice"] += " No intakes listed. Availability unknown."
        return result_envelope([row], meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify Ara programme data ({exc})", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, m["returned"], "of", m["total"], m["notice"])
        if m["partial"]:
            print("Partial. Sitemap entries skipped", m["skipped_count"], *m["skipped"], *m["issues"], sep=" | ")
        for r in data["results"]:
            if "title" not in r:
                print(r["url"], r["sitemap_modified"] or "modified date unknown")
                continue
            print(r["title"], r["reference"], "sitemap modified", r["sitemap_modified"] or "unknown")
            for label, value in r["information"].items():
                print(label, value or "unknown", sep=" | ")
            if r["skipped"]:
                print("Programme rows skipped", r["skipped_count"])
            print("Additional Equipment/Fees", r["additional_equipment_fees"] or "unknown")
            for fee in r["fees"]:
                print(fee["year"], *(f"{k} {v or 'unknown'}" for k, v in fee["fields"].items()), sep=" | ")
            for intake in r["intakes"]:
                print(intake["start_date"], intake["campus"] or "campus unknown", intake["label"], sep=" | ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
