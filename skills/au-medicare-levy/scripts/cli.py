#!/usr/bin/env python3
"""Read the ATO's published single or family Medicare levy reduction thresholds."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.ato.gov.au"
BASE = (f"https://{HOST}/individuals-and-families/medicare-and-private-health-insurance/"
        "medicare-levy/medicare-levy-reduction/medicare-levy-reduction-")
URLS = {"single": BASE + "for-low-income-earners", "family": BASE + "family-income"}
OWNER = "Australian Taxation Office"
LICENCE = "© Australian Taxation Office for the Commonwealth of Australia. No implied endorsement."
NOTE = ("Medicare levy reduction only. SAPTO means seniors and pensioners tax offset. "
        "Additional conditions apply. Eligibility, levy payable and surcharge are outside scope.")
AUD = r"\$[1-9]\d{0,2}(?:,\d{3})*"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(cell):
    text = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", cell)).split())
    return re.sub(r" (?=[:)])", "", text)


def dollars(text):
    if not re.fullmatch(AUD, text):
        raise ValueError("invalid dollar threshold")
    return int(text[1:].replace(",", ""))


def pair(label, low, high):
    lo, hi = dollars(low), dollars(high)
    if lo >= hi:
        raise ValueError("inconsistent lower and upper thresholds")
    return dict(category=label, lower_threshold_aud=lo, upper_threshold_aud=hi)


def single(page):
    table, = re.findall(r"<table>(.*?)</table>", page, re.S)
    caption, = re.findall(r"<caption>(.*?)</caption>", table, re.S)
    if (clean(caption) != "Table: Medicare levy thresholds for a single individual"
            or table.count("<tr") != 3 or table.count("</tr>") != 3):
        raise ValueError("changed single table")
    headers, senior, other = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if [clean(h) for h in re.findall(r"<th>(.*?)</th>", headers, re.S)] != [
            "Category", "Lower threshold", "Upper threshold"]:
        raise ValueError("changed threshold columns")
    results, skipped = [], []
    for row, category in ((senior, "If you're entitled to the Seniors and pensioners tax offset"),
                          (other, "All other taxpayers")):
        name, low, high = [clean(c) for c in re.findall(r"<td>(.*?)</td>", row, re.S)]
        if name != category or row.count("<td") != 3 or row.count("</td>") != 3:
            raise ValueError("changed taxpayer category")
        if row == senior:
            if not high.endswith("(see note 1)"):
                raise ValueError("missing SAPTO reference")
            high = high.removesuffix("(see note 1)").rstrip()
        try:
            results.append(pair(name, low, high))
        except ValueError:
            skipped.append(name)
    if not results:
        raise ValueError("no complete threshold pairs")
    note, = re.findall(rf"Note 1: The entitlement to the seniors and pensioners tax offset "
                       rf"\(SAPTO\) for singles ceases when the rebate income reaches {AUD}\.", clean(page))
    return results, note, skipped


def family(page):
    text = clean(page)
    low, low_sapto, low_child = one(
        rf"The lower family income threshold is either: ({AUD}) ({AUD}) if you're entitled to the SAPTO\. "
        rf"The lower family income threshold increases by ({AUD}) for each dependent child\.", text)
    high, high_sapto, note, high_child = one(
        rf"The upper family income threshold is either: ({AUD}) ({AUD}) "
        rf"(if you're entitled to SAPTO \(if your entitlement to the SAPTO reduces to zero before you reach "
        rf"the upper limit you must use the non SAPTO thresholds\)\.) "
        rf"The upper income threshold increases by ({AUD}) for each dependent child\.", text)
    rows = [pair("Non-SAPTO", low, high), pair("SAPTO", low_sapto, high_sapto)]
    for row in rows:
        row.update(lower_increase_per_dependent_child_aud=dollars(low_child),
                   upper_increase_per_dependent_child_aud=dollars(high_child))
    return rows, note, []


def one(pattern, text):
    matches = re.findall(pattern, text)
    if len(matches) != 1:
        raise ValueError("missing or ambiguous threshold wording")
    return matches[0]


def parse(page, kind, today):
    if "</html>" not in page or re.search(r"""rel=["']next|line-through|<(?:s|strike|del)\b""", page, re.I):
        raise ValueError("incomplete or changed page")
    stamp, = re.findall(r"<strong>Last updated </strong>(\d{1,2} \w+ 20\d\d)", page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    basis = "taxable income" if kind == "single" else "family income"
    start, end = one(rf"In (20\d\d)[–-](\d\d), you don't have to pay the Medicare levy if your {basis} "
                     rf"is equal to or less than the (?:lower Medicare levy|family income) threshold\.", clean(page))
    if (int(end) != (int(start) + 1) % 100 or updated.year != int(start) + 1 or updated > today
            or int(start) < today.year - (today.month < 7) - 1):
        raise ValueError("stale or inconsistent income year and update date")
    rows, note, skipped = single(page) if kind == "single" else family(page)
    return rows, dict(income_year=f"{start}-{end}", latest_data=updated.isoformat(), sapto_note=note, basis=basis,
                      total=len(rows) + len(skipped), skipped=len(skipped),
                      skipped_categories=skipped, partial=bool(skipped))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=URLS)
    parser.add_argument("--json", action="store_true")
    url = URLS["single"]

    def meta():
        return provenance(url, OWNER, licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        url = URLS[args.kind]
        zone = ZoneInfo("Australia/Sydney")
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_500_000)
        rows, fields = parse(page, args.kind, datetime.now(zone).date())
        details = meta()
        details.update(**fields, currency="AUD", scope=NOTE, returned=len(rows), paging_complete=True)
        return result_envelope(rows, details)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone data. Install tzdata.", meta())
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, f"Unexpected response: {exc}", meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Network error: {exc}. Try an Australian connection.", meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Medicare levy thresholds: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("{licence} | {source_url} | updated {latest_data} | retrieved {retrieved_at}".format(**info))
        print("{income_year} | {basis} | AUD | {returned}/{total} categories | paging complete".format(**info))
        if info["partial"]:
            print("Partial. Skipped", info["skipped"], "unreadable category:", *info["skipped_categories"])
        print(NOTE)
        for row in data["results"]:
            print("{category} | lower {lower_threshold_aud:,} | upper {upper_threshold_aud:,}".format(**row))
            if "lower_increase_per_dependent_child_aud" in row:
                print("  Increase per dependent child | lower {lower_increase_per_dependent_child_aud:,} | "
                      "upper {upper_increase_per_dependent_child_aud:,}".format(**row))
        print("SAPTO", info["sapto_note"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
