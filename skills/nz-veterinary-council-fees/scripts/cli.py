#!/usr/bin/env python3
"""Read the fee tables published by the Veterinary Council of New Zealand."""
from collections import Counter
from datetime import datetime
import argparse
import unicodedata
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "vetcouncil.org.nz"
URL = "https://vetcouncil.org.nz/Web/Web/2.Resources/Fees.aspx"
OWNER = "Veterinary Council of New Zealand"
NOTE = ("NZD. APC years start in April (Pacific/Auckland). Discount cutoffs without a year do not confirm "
        "availability. Other tables are undated. Refunds excluded.")
MONEY = re.compile(r"\$(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{2})?")
INVALID = re.compile(r"""\baria-hidden\s*=\s*['"]?true\b|<(?:del|s|strike)\b|\shidden\b|display\s*:\s*none|visibility\s*:\s*hidden|line-through|�""", re.I)


class Invalid(Exception):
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


def table_rows(block, section, year, skipped):
    records = re.findall(r"<tr\b[^>]*>.*?</tr>", block, re.S)
    first = "Application type" if section == "registration" else "Fee"
    if (len(records) < 2 or len(records) != block.count("<tr") or len(records) != block.count("</tr>")
            or re.search(r"rowspan|colspan", block, re.I) or INVALID.search(records[0])
            or INVALID.search(re.sub(r"<tr\b[^>]*>.*?</tr>", "", block, flags=re.S))
            or "<td" in records[0] or [clean(s) for s in re.findall(r"<th\b[^>]*>(.*?)</th>", records[0], re.S)]
            != [first, "GST inclusive", "GST exclusive"]):
        raise ValueError(f"Unverified columns in {section}")
    cells = [[clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", r, re.S)] for r in records[1:]]
    counts = Counter(f[0].casefold() for f in cells if f)
    for i, (raw, fields) in enumerate(zip(records[1:], cells), 1):
        if (len(fields) != 3 or raw.count("<td") != 3 or raw.count("</td>") != 3 or "<th" in raw
                or INVALID.search(raw) or not fields[0] or counts[fields[0].casefold()] != 1
                or not all(MONEY.fullmatch(f) for f in fields[1:])):
            skipped.append(f"{section} {year or 'undated'} row {i}: {(fields and fields[0]) or 'unknown'}")
            continue
        yield dict(section=section, practising_year=year, item=fields[0],
                   gst_inclusive=fields[1], gst_exclusive=fields[2])


def schedule(page, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "</html>" not in page or page.count("<h1>Our fees</h1>") != 1:
        raise ValueError("Incomplete fee page")
    empty_page.no_next_page(page)
    nav, = re.findall(r"<h1>Our fees</h1>.*?(<ul\b.*?</ul>)", page, re.S)
    keys = [k for k in re.findall(r'href="#([^"]+)"', nav) if not k.startswith("refunds-")]
    blocks = re.findall(r'(<h2 id="([^"]+)"[^>]*>.*?</h2>)(.*?)(?=<h2\b|</html>)', page, re.S)
    groups = [(h, k, b) for h, k, b in blocks if "<table" in b]
    if (keys != [k for h, k, b in groups] or len(set(keys)) != len(keys)
            or not {"registration-applications", "other-fees"}.issubset(keys)
            or len(keys) != page.count("<table") or len(keys) != page.count("</table>")):
        raise ValueError("Fee tables do not match page index")
    rows, skipped, years = [], [], []
    for heading, key, block in groups:
        title = clean(heading)
        year = None
        if INVALID.search(heading):
            raise ValueError("Unreadable heading")
        if key == "registration-applications" and title == "Registration applications":
            section = "registration"
        elif key == "other-fees" and title.startswith("Other fees"):
            section = "other"
        else:
            section = "apc"
            match = re.fullmatch(r"apc-([0-9]{4})-([0-9]{4})", key)
            if not match or int(match[2]) != int(match[1]) + 1:
                raise ValueError("Unexpected fee section")
            year = f"{match[1]} – {match[2]}"
            if (title != f"Annual practising certificate (APC) applications for the {year} practising year"
                    or f"ending 31 March {match[2]}" not in clean(block.split("<table")[0])
                    or f"APC fees for {year}" not in clean(nav)):
                raise ValueError("Inconsistent APC dates")
            years.append(int(match[1]))
        rows.extend(table_rows(block, section, year, skipped))
    if not rows or today.year - (today.month < 4) not in years:
        raise ValueError("Missing current practising year or no readable fees")
    return rows, skipped


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--section", choices=["apc", "registration", "other"])
    parser.add_argument("--item", help="part of published fee label")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.item)
        if args.item is not None and not term:
            raise Invalid("Supply non-blank search text")
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=600000, same_page=True)
        rows, skipped = schedule(page, datetime.now(NZ).date())
        matches = [r for r in rows if (not args.section or args.section == r["section"]) and term in plain(r["item"])]
        if not matches:
            if skipped:
                raise ValueError("No verified match in partial table. Skipped " + ", ".join(skipped))
            raise Invalid("No matching fee in published tables. Omit filters for all sections.")
        meta = provenance(URL, OWNER, licence="© VCNZ – All Rights Reserved.")
        meta.update(currency="NZD", timezone="Pacific/Auckland", latest_data=None,
                    total=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, warning=NOTE)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Council fee schedule ({exc})", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "| NZD |", meta["returned"], "of", meta["total"], "fees on one page")
        print(NOTE)
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"], sep="\n")
        for r in data["results"]:
            print(r["section"], r["practising_year"] or "undated", r["item"], r["gst_inclusive"] + " incl GST",
                  r["gst_exclusive"] + " excl GST", sep=" | ")
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
