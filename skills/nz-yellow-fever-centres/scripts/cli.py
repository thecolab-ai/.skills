#!/usr/bin/env python3
"""Read Health NZ's authorised yellow fever vaccination centre directory."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch
from nztime import NZ

OWNER = "Health New Zealand | Te Whatu Ora"
URL = ("https://www.healthnz.govt.nz/health-topics/immunisations/vaccines-aotearoa/"
       "yellow-fever-vaccine/authorised-yellow-fever-vaccination-centres")
RIGHTS = "CC BY 4.0 with exceptions. Extracted from Health NZ. https://www.healthnz.govt.nz/copyright"
LIMIT = "Some centres may only offer yellow fever vaccination to their registered patients."
NOTE = LIMIT + " Confirm access directly. No information about stock or appointment availability."
ITEM = re.compile(r'(?=<div\b[^>]*\bclass="accordion-item")')
BODY = re.compile(r'(<div\b[^>]*\bclass="accordion-body"[^>]*>)')
HIDDEN = re.compile(r"<!--|<(?:del|strike|s)\b|<[^>]*?(?:\shidden\b|display\s*:\s*none|visibility\s*:\s*hidden|line-through)", re.I)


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


def text(value):
    value = re.sub(r'<span class="sr-only">external link</span>', " ", value)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def centres(table, region, area, rows, skipped, *, withdrawn):
    head, body = table.split("</thead>")
    columns = [text(v) for v in re.findall(r"<td\b[^>]*>(.*?)</td>", head, re.S)]
    if columns != ["Vaccinating centre", "Street address"] or "</tbody>" not in body:
        raise ValueError(f"Changed table in {region}")
    wrapper, *blocks = re.split(r"(?=<tr\b)", body)
    withdrawn = withdrawn or HIDDEN.search(head + wrapper)
    if not blocks or body.count("</tr>") > len(blocks):
        raise ValueError(f"Incomplete table in {region}")
    for pos, block in enumerate(blocks, 1):
        if withdrawn:
            skipped.append(f"{region} / {area} row {pos} (hidden or withdrawn table)")
            continue
        cells = [text(v) for v in re.findall(r"<td\b[^>]*>(.*?)</td>", block, re.S)]
        if (len(cells) != 2 or not all(cells) or block.count("<td") != 2 or block.count("</tr>") != 1
                or "\ufffd" in block or HIDDEN.search(block) or re.search(r"rowspan|colspan", block, re.I)):
            skipped.append(f"{area} row {pos} ({text(block)[:100] or 'unreadable'})")
            continue
        rows.append(dict(region=region, area=area, centre=cells[0], address=cells[1]))


def parse(page, today):
    empty_page.no_next_page(page)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ("</html>" not in page or "<!--" in page or re.search(r"[?&]page=", page, re.I)
            or LIMIT.lower() not in page.lower()):
        raise ValueError("Incomplete directory or changed patient restrictions")
    (stamp, label), = re.findall(r'Last updated&nbsp;</span>\s*<time datetime="([^"]+)"[^>]*>(.*?)</time>', page, re.S)
    updated = datetime.strptime(text(label), "%d %B %Y").date()
    if updated.isoformat() != stamp or updated > today:
        raise ValueError("Unverified directory date")
    groups = ITEM.split(page)[1:]
    if not groups or len(groups) != page.count('class="accordion-body"'):
        raise ValueError("Missing or changed region panels")
    rows, skipped, seen = [], [], set()
    for group in groups:
        header, wrapper, body = BODY.split(group)
        withdrawn = bool(HIDDEN.search(header + wrapper))
        name, = re.findall(r'<h3 class="accordion-header">(.*?)</h3>', header, re.S)
        region = text(name)
        if not region or region in seen or "\ufffd" in region:
            raise ValueError("Unverified region heading")
        seen.add(region)
        content = body.split('<div class="row">')[0]
        parts = re.split(r"(<table\b[^>]*>.*?)</table>", content, flags=re.S)
        if body.count("<table") != len(parts[1::2]):
            raise ValueError("Missing tables in " + region)
        if len(parts) == 1:
            if withdrawn or HIDDEN.search(content):
                skipped.append(f"{region} (hidden or withdrawn notice)")
                continue
            notice = text(content)
            if (region not in notice or "not currently have any authorised yellow fever vaccination centres" not in notice):
                skipped.append(f"{region} (unverified notice)")
                continue
            rows.append(dict(region=region, no_centres_notice=notice))
            continue
        for prefix, table in zip(parts[::2], parts[1::2]):
            intro = text(prefix)
            marker = "Authorised yellow fever vaccination centres in "
            if marker not in intro:
                raise ValueError("Missing table introduction in " + region)
            area = intro.split(marker)[-1].rstrip(".")
            subtitles = re.findall(r"<h3>(.*?)</h3>", prefix, re.S)
            if subtitles and text(subtitles[-1]) != area:
                area = text(subtitles[-1]) + " — " + area
            centres(table, region, area, rows, skipped, withdrawn=withdrawn or bool(HIDDEN.search(prefix)))
    return updated, rows, skipped


def metadata(latest=None):
    return provenance(URL, OWNER, licence=RIGHTS, latest_data=latest)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--find", help="part of a centre, address, region or area name, ignoring case and macrons")
    parser.add_argument("--json", action="store_true")
    meta = metadata()
    try:
        args = parser.parse_args(argv)
        term = plain(args.find.strip()) if args.find is not None else ""
        if args.find is not None and not term:
            raise Invalid("Enter a search term or omit --find for the directory")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.healthnz.govt.nz"}, timeout=24, max_bytes=2000000, same_page=True)
        today = datetime.now(NZ).date()
        updated, rows, skipped = parse(page, today)
        results = [r for r in rows if any(term in plain(r.get(k, "")) for k in ("centre", "region", "address", "area"))]
        meta = metadata(updated.isoformat())
        meta.update(updated_days_ago=(today - updated).days, timezone="Pacific/Auckland", note=NOTE,
                    total=len(rows) + len(skipped), returned=len(results), paging_complete=True,
                    returned_centres=sum("centre" in r for r in results), partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)
        if not results:
            if skipped:
                return error_envelope(6, "No verified match in incomplete directory", meta)
            raise Invalid("No matching directory entry. Check region names and spelling")
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify directory: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(RIGHTS, NOTE)
        print("Directory updated", m["latest_data"], "NZ time,", m["updated_days_ago"], "days ago")
        print(m["returned"], "of", m["total"], "entries on one page, including", m["returned_centres"], "matched centres")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(*row.values(), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
