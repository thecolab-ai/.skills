#!/usr/bin/env python3
"""Read the University of Auckland 2027 undergraduate estimates."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.auckland.ac.nz"
BASE = f"https://{HOST}/en/study/fees-and-money-matters/tuition-fees"
URLS = {t: f"{BASE}/{t}-student-fees/undergraduate-{t}-fees.html" for t in ("domestic", "international")}
OWNER = "University of Auckland"
LICENCE = "© University of Auckland. Use restrictions apply. Written permission required for commercial use."
NOTICE = ("2027 estimates in NZD. Update date unknown, figures may change. "
          "Actual fees depend on course selection. Conjoint loads differ.")
PRICE = r"[1-9]\d?,\d{3}\.\d{2}"


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def estimate(name, amount, kind, after, service):
    included = False
    warning = None
    low = high = None
    if name == "Study Abroad" and kind == "international":
        fee = re.fullmatch(r"NZ\$([1-9]\d?,\d{3})\*\*", amount)
        if not fee or "**Includes Student Services Fee. Estimate for one semester (60 points)." not in after:
            raise ValueError("Unverified Study Abroad basis")
        low = high = fee[1].replace(",", "")
        included = True
    elif name == "Certificate in Health Sciences" and kind == "domestic" and amount == "$0.00*":
        if "will have zero fees in 2026" not in after:
            raise ValueError("Certificate condition changed")
        warning = "Footnote specifies 2026. The 2027 fee is unknown."
    else:
        prefix = "NZ" if kind == "international" else ""
        pattern = rf"{prefix}\$({PRICE})(?: - {prefix}\$({PRICE}))?"
        fee = re.fullmatch(pattern, amount)
        if fee:
            low = fee[1].replace(",", "")
            high = (fee[2] or fee[1]).replace(",", "")
            if int(high.replace(".", "")) < int(low.replace(".", "")):
                raise ValueError("Reversed range")
        elif kind == "international" and name.startswith("Bachelor of Medicine ") and re.fullmatch(r"NZ\$\d{2},\d{2}\.\d{2}", amount):
            warning = "Malformed amount in source. The 2027 fee is unknown."
        else:
            raise ValueError("Unexpected fee or footnote")
    return dict(programme=name, source_display=amount, estimate_low_nzd=low, estimate_high_nzd=high,
                period="semester" if included else "year", points=60 if included else 120,
                services_fee_included=included, separate_services_fee=None if included else service, warning=warning)


def parse(page, kind):
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if clean(title) != f"Undergraduate fees for {kind} students" or "</html>" not in page:
        raise ValueError("Unexpected student table")
    intro = clean(page.split("<table", 1)[0])
    if ("estimated tuition fees for 2027." not in intro or "studying full time" not in intro
            or "(120 points)" not in intro):
        raise ValueError("Changed estimate year or points")
    fee, = re.findall(r"Student Services Fee of \$(\d+\.\d\d) per point, estimated at "
                      r"\$(\d,\d{3}\.\d\d) for full-time study \(120 points\)", clean(page))
    service = dict(nzd_per_point=fee[0], nzd_for_120_points=fee[1].replace(",", ""))
    if kind == "international":
        block, = re.findall(r'<h2 id="2027-fees">2027 fees</h2>(.*?)<h2 id="2028-fees">', page, re.S)
        if "In 2027, you will also pay a Student Services Fee" not in clean(page):
            raise ValueError("Unverified services fee year")
    else:
        block = page
    table, = re.findall(r"<table\b[^>]*>(.*?)</table>", block, re.S)
    header, *records = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if ([clean(v) for v in re.findall(r"<th>(.*?)</th>", header, re.S)] != ["Programme", "Estimated fees"]
            or table.count("<tr") != len(records)+1 or table.count("</tr>") != len(records)+1
            or "</tbody>" not in table or not records):
        raise ValueError("Incomplete programme table")
    rows = []
    after = clean(block.split("</table>")[1])
    for record in records:
        name, amount = [clean(v) for v in re.findall(r"<td>(.*?)</td>", record, re.S)]
        if not name or record.count("<td") != 2 or any(r["programme"] == name for r in rows):
            raise ValueError("Invalid or duplicate programme")
        rows.append(estimate(name, amount, kind, after, service))
    return rows


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("table", choices=URLS)
    parser.add_argument("--programme", help="part of published programme name")
    parser.add_argument("--json", action="store_true")
    url = URLS["domestic"]
    try:
        args = parser.parse_args(argv)
        url = URLS[args.table]
        term = (args.programme or "").strip().casefold()
        if args.programme is not None and not term:
            raise Invalid("Specify a programme")
        rows = parse(nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=2000000), args.table)
        matches = [r for r in rows if term in r["programme"].casefold()]
        if not matches:
            raise Invalid("No matching 2027 entry. Omit --programme to see the table.")
        meta = provenance(url, OWNER, licence=LICENCE, latest_data="2027")
        meta.update(table=args.table, year=2027, listed=len(rows), returned=len(matches),
                    total=len(matches), paging_complete=True, notice=NOTICE)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify fees ({exc}). Check the University table.", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, meta["table"], "|", meta["total"], "of", meta["listed"], "programmes")
        print(NOTICE)
        for r in data["results"]:
            print(r["programme"], "|", r["period"], r["points"], "points |", r["warning"] or r["source_display"])
            if r["services_fee_included"]:
                print("  Student Services Fee included")
            else:
                fee = r["separate_services_fee"]
                print("  Separate Student Services Fee NZD", fee["nzd_per_point"], "per point,",
                      fee["nzd_for_120_points"], "for 120 points")
        print(LICENCE, meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
