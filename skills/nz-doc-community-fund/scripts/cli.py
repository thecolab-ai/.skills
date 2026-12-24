#!/usr/bin/env python3
"""Find New Zealand DOC Community Fund awards for a published round."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.doc.govt.nz"
BASE = "https://" + HOST + "/get-involved/funding/doc-community-fund/successful-applications-"
OWNER = "Department of Conservation (NZ)"
LICENCE = "Crown copyright CC BY 4.0"
NOTE = "Award amounts in NZD excluding GST. Historical round only. No payment or current project status."
# Verified project count and unrounded sum of all project rows, not the rounded introduction.
CHECKS = {"2025": (20, 9_204_993), "2026": (20, 9_200_000)}
HEADERS = {
    "2025": ["Region", "Applicant", "Project title", "Funding awarded (excl. GST)", "Project description"],
    "2026": ["Region", "Applicant", "Project Title", "Project Summary", "Funding awarded (ex GST)"],
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def amount(label):
    if not re.fullmatch(r"\$[1-9]\d{0,2}(?:,\d{3})+", label):
        raise ValueError("Unexpected award format")
    return int(label[1:].replace(",", ""))


def parse(page, year):
    empty_page.no_next_page(page)
    body = re.sub(r"(?is)<(script|style).*?</\1>", "", page)
    if "</html>" not in body or "\ufffd" in body or re.search(r"[?&]page=", body):
        raise ValueError("Incomplete or paged report")
    table, = re.findall(r"<table\b[^>]*>(.*?)</table>", body, re.S)
    caption, = re.findall(r"<caption>(.*?)</caption>", table)
    headers = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    if caption != f"DOC Community Fund projects {year}" or headers != HEADERS[year]:
        raise ValueError("Unexpected round or award columns")
    expected, total = CHECKS[year]
    raw = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)[1:]
    if len(raw) != expected + int(year == "2026") or len(raw)+1 != len(re.findall(r"<tr\b", table)):
        raise ValueError("Unexpected project count")
    rows = []
    for i, line in enumerate(raw):
        cells = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", line, re.S)]
        if len(cells) != line.count("<td") or not all(cells):
            raise ValueError("Missing award fields")
        if i == expected:
            if len(cells) != 2 or cells[0] != "TOTAL" or amount(cells[1]) != total:
                raise ValueError("Unexpected report total")
            continue
        if year == "2025":
            region, applicant, title, value, description = cells
        else:
            region, applicant, title, description, value = cells
        rows.append(dict(region=region, applicant=applicant, project=title, description=description,
                         award_nzd_ex_gst=amount(value)))
    if (len({(r["applicant"], r["project"]) for r in rows}) != expected
            or sum(r["award_nzd_ex_gst"] for r in rows) != total):
        raise ValueError("Duplicate or changed grant awards")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", choices=CHECKS)
    parser.add_argument("--region", help="exact DOC region")
    parser.add_argument("--search", help="part of applicant name or project title")
    parser.add_argument("--json", action="store_true")
    url = BASE + "2026/"

    def meta():
        return provenance(url, OWNER, licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        url = BASE + args.year + "/"
        if any(v is not None and not plain(v.strip()) for v in (args.search, args.region)):
            raise InputError("Supply nonblank filters")
        region, term = [plain((v or "").strip()) for v in (args.region, args.search)]
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=700_000, same_page=True)
        awards = parse(page, args.year)
        rows = [r for r in awards if (not region or plain(r["region"]) == region)
                and any(term in plain(r[k]) for k in ("project", "applicant"))]
        if not rows:
            raise InputError("No matching award. Check the round, DOC region and name.")
        return result_envelope(rows, dict(meta(), total=len(rows), listed=len(awards), paging_complete=True,
                                          latest_data=args.year, note=NOTE, currency="NZD",
                                          round_sum_nzd_ex_gst=sum(r["award_nzd_ex_gst"] for r in awards)))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify DOC Community Fund awards: {exc}", meta())


def main(argv):
    data = lookup(argv)
    info = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], info["source_url"], file=sys.stderr)
    else:
        print(f"DOC Community Fund {info['latest_data']} | {info['total']} of {info['listed']} awards")
        print(NOTE, f"All project rows sum to NZD {info['round_sum_nzd_ex_gst']:,} excluding GST.")
        for row in data["results"]:
            print(row["region"], row["applicant"], row["project"], f"NZD {row['award_nzd_ex_gst']:,}", sep=" | ")
            print(row["description"])
        print(OWNER, LICENCE, info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
