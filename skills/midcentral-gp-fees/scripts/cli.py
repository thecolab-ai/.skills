#!/usr/bin/env python3
"""Read THINK Hauora's MidCentral general practice fee and enrolment table."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import quote

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "https://www.thinkhauora.nz"
URL = HOST + "/general-practice-fees"
BANDS = dict(feeone="0 to 13", feetwo="14 to 17", feethree="18 to 24",
             feefour="25 to 44", feefive="45 to 65", feesix="Over 65")
NOTE = ("NZD by age in years. Update date unknown. A dash means fee unknown. "
        "Fees can vary with enrolment, services, hours and Community Services Card. "
        "Enrolling is the page filter only. Confirm fees and availability with the practice.")


# Catch both rel tokens and numbered continuations of the current URL.
NEXT_LINK = re.compile(
    r"""\srel\s*=\s*(?:["'](?:[^"'>]*\s)?)?next(?=[\s"'/>])"""
    r"""|\shref\s*=\s*["']?\?paged?=(?:[2-9]|[1-9]\d+)\b""", re.I)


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
    return " ".join(html.unescape(text).split())


def csc_marker(block):
    """Only interpret a single known icon in the labelled CSC cell."""
    cells = re.findall(r'<div class="csc">(.*?)</div>', block, re.S)
    if len(cells) == 1:
        icon = re.fullmatch(r'\s*<span>CSC Scheme:</span>\s*'
                            r'<img\s+src="[^"]*/(check|times)-circle-solid\.svg"[^>]*>\s*', cells[0])
        if icon:
            return icon[1] == "check"
    return None


def practice_blocks(table):
    # Only list items directly in FilterContainer start a new practice.
    starts = []
    depth = 1
    for tag in re.finditer(r"<(/?)(ul|ol|li)\b[^>]*>", table, re.I):
        closing, element = tag.groups()
        if element.lower() == "li":
            if depth == 1 and not closing:
                starts.append(tag.start())
            continue
        depth += -1 if closing else 1
        if depth == 0:
            if element.lower() != "ul" or not starts or table[:tag.start()].count("Health Centre:") > len(starts):
                raise ValueError("Missing or unexpected practices")
            starts.append(tag.start())
            return [table[a:b] for a, b in zip(starts, starts[1:])]
    raise ValueError("Incomplete practice list")


def parse(page):
    if "</html>" not in page or NEXT_LINK.search(page) or re.search(r'[?&]page=|Load more', page, re.I):
        raise ValueError("Incomplete or paginated fee page")
    prefix, table = page.split('<ul id="FilterContainer" class="listitems">')
    blocks = practice_blocks(table)
    if '<option value="enrolling">Currently Enrolling</option>' not in prefix:
        raise ValueError("Missing complete table or enrolment filter")
    options, = re.findall(r'<select [^>]*class="filterby region"[^>]*>(.*?)</select>', prefix, re.S)
    choices = re.findall(r'<option value="([\w-]+)">([^<]+)</option>', options)
    regions = dict(choices)
    if len(regions) != len(choices):
        raise ValueError("Duplicate region identifier")
    header = prefix.split('<div class="practicefeeslist">')[-1]
    if not regions or re.findall(r'<div class="(fee\w+)">([^<]+)</div>', header) != list(BANDS.items()):
        raise ValueError("Changed age bands or region options")

    paths = Counter(path for block in blocks for path in re.findall(r'href="(/gp/[^"]+)"', block))
    rows, skipped = [], []
    for pos, block in enumerate(blocks, 1):
        name = f"practice row {pos}"
        try:
            centre, = re.findall(r'<div class="centre">(.*?)</div>', block, re.S)
            label, = re.findall(r'<p class="rteBlock">([^<]+)</p>', centre)
            name = clean(label) or name
            path, = re.findall(r'<a href="(/gp/[\w -]+)">', centre)
            classes, = re.findall(r'<li class="row ([^"]+)">', block)
            fields = classes.split()
            region, = [v for v in fields if v != "enrolling"]
            if (not clean(label) or "\ufffd" in name or region not in regions or paths[path] != 1
                    or block.count('href="/gp/') != 1 or block.count("</li>") != 1):
                raise ValueError
            cells = re.findall(r'<div class="(fee\w+)">\s*<span>([^<]+):</span>\s*'
                               r'<p class="rteBlock">([^<]*)</p>\s*</div>', block)
            if (block.count('class="fee') != len(BANDS)
                    or [(k, age) for k, age, _ in cells] != list(BANDS.items())):
                raise ValueError
            prices = {age: clean(fee) for _, age, fee in cells}
            if any(not re.fullmatch(r"-|\$\d+\.\d\d", fee) for fee in prices.values()):
                raise ValueError
        except ValueError:
            skipped.append(name)
            continue
        rows.append(dict(practice=name, region=clean(regions[region]), url=HOST + quote(path),
                         marked_enrolling="enrolling" in fields, csc_scheme=csc_marker(block), fees_nzd=prices))
    return rows, skipped


def metadata():
    return provenance(URL, "THINK Hauora", licence="All rights reserved by THINK Hauora.")


def fetch():
    raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.thinkhauora.nz"}, timeout=20, max_bytes=800000)
    if final.split("#", 1)[0].removesuffix("/") != URL.removesuffix("/"):
        raise ValueError("Redirected away from the requested page")
    return raw.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--find", help="part of a practice or region name, ignoring case and macrons")
    parser.add_argument("--region", help="match part of the region name only")
    parser.add_argument("--enrolling", action="store_true", help="only practices marked Currently Enrolling")
    parser.add_argument("--json", action="store_true")
    meta = metadata()
    try:
        args = parser.parse_args(argv)
        term, region = plain(args.find), plain(args.region)
        if args.region is not None and not region:
            raise Invalid("Enter a region, or omit --region")
        if args.find is not None and not term:
            raise Invalid("Enter a practice or region, or omit --find")
        page = fetch()
        meta = metadata()
        rows, skipped = parse(page)
        matches = [r for r in rows if (not args.enrolling or r["marked_enrolling"])
                   and region in plain(r["region"])
                   and (term in plain(r["practice"]) or term in plain(r["region"]))]
        meta.update(updated_date=None, note=NOTE, total=len(rows) + len(skipped), returned=len(matches),
                    paging_complete=True, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if not matches:
            if skipped:
                return error_envelope(6, "No verified match in incomplete practice data", meta)
            raise Invalid("No matching practice. Omit filters to list all practices")
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify MidCentral fee table: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, file=sys.stderr)
    else:
        print("THINK Hauora", URL, "retrieved", m["retrieved_at"])
        print(NOTE)
        print(m["returned"], "of", m["total"], "practice entries on one page")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["practice"], row["region"], row["url"], sep=" | ")
            print("Marked Currently Enrolling" if row["marked_enrolling"] else "No enrolment marker")
            print("CSC Scheme", {True: "tick", False: "cross", None: "unknown"}[row["csc_scheme"]])
            print(" | ".join(f"{age} {fee}" for age, fee in row["fees_nzd"].items()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
