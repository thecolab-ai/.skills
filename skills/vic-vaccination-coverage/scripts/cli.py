#!/usr/bin/env python3
"""Read historical Victorian childhood vaccination percentages for research."""
import unicodedata
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.health.vic.gov.au"
URL = "https://www.health.vic.gov.au/immunisation/vaccination-coverage-rates-for-victoria"
OWNER = "Victorian Department of Health"
LICENCE = "© State of Victoria. Limited copies as permitted under the Copyright Act 1968 (Cth)."
NOTE = ("Historical rolling annual average. Present coverage unknown. The whole population includes "
        "Aboriginal and Torres Strait Islander children. No denominators published in these tables.")
EXPECTED = {1: ("DTP", "Hep B", "HIB", "Pneumo", "Polio", "Fully"),
            2: ("DTP", "Hep B", "HIB", "MenC", "MMR", "Pneumo", "Polio", "Varicella", "Fully"),
            5: ("DTP", "Polio", "Fully")}
QUARTERS = ("March", "June", "September", "December")
HEADINGS = ["Vaccine", "Whole Population", "Aboriginal & Torres Strait Islander Population"]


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


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def period(markup, today):
    intro = clean(markup)
    line, = re.findall(r"rolling annual average combining the (.*?) assessment quarters\.", intro)
    parts = re.split(", | and ", line)
    sequence = []
    for quarter in parts:
        month, year = quarter.split()
        if not re.fullmatch("20[0-9]{2}", year):
            raise ValueError("Invalid assessment year")
        sequence.append(int(year) * 4 + QUARTERS.index(month))
    if sequence != list(range(sequence[0], sequence[0] + 4)):
        raise ValueError("Expected four consecutive assessment quarters")
    current = today.year * 4 + (today.month - 1) // 3
    if sequence[-1] > current:
        raise ValueError("Future assessment period")
    return parts


def percentage(value):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?%", value) or float(value[:-1]) > 100:
        raise ValueError("Missing or invalid percentage")
    return value


def cohort(block, age):
    label = f"{age * 12} months to less than {age * 12 + 3} months"
    heading, = re.findall(r"<h3\b[^>]*>(.*?)</h3>", block, re.S)
    if clean(heading) != f"Age cohort {age} year{'s' if age != 1 else ''} ({label})":
        raise ValueError("Changed age cohort")
    table, = re.findall(r"<table>(.*?)</table>", block, re.S)
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if len(rows) != len(EXPECTED[age]) + 1 or table.count("<tr") != len(rows):
        raise ValueError("Incomplete coverage table")
    if [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)] != HEADINGS:
        raise ValueError("Unexpected population columns")
    results = []
    for name, row in zip(EXPECTED[age], rows[1:]):
        vaccine, whole, group = [clean(c) for c in re.findall(r"<td>(.*?)</td>", row, re.S)]
        if vaccine != name or row.count("<td") != 3:
            raise ValueError("Unexpected vaccine or column")
        results.append(dict(age_years=age, cohort=label, measure=name,
                            whole_population=percentage(whole),
                            aboriginal_and_torres_strait_islander_population=percentage(group)))
    return results


def parse(page, today):
    if "</html>" not in page:
        raise ValueError("Truncated report")
    empty_page.no_next_page(page)
    _, section = page.split("Childhood vaccination rates Victoria</h2>")
    section = section.split("</main>")[0]
    blocks = re.split(r'(?=<h3 id="age-cohort-)', section)
    if len(blocks) != 4:
        raise ValueError("Expected three cohort tables")
    quarters = period(blocks[0], today)
    results = []
    for age, block in zip(EXPECTED, blocks[1:]):
        table, end, _ = block.partition("</table>")
        results.extend(cohort(table + end, age))
    return quarters, results


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--age", type=int, choices=EXPECTED, help="Age cohort in years")
    parser.add_argument("--vaccine", default="Fully", help="Table label, e.g. MMR. Default Fully")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        choices = EXPECTED[args.age] if args.age else EXPECTED[2]
        key = plain(args.vaccine)
        if key not in [plain(v) for v in choices]:
            raise Invalid("Choose a published measure for this age: " + ", ".join(choices))
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], max_bytes=1_000_000, timeout=15, same_page=True)
        quarters, results = parse(page, datetime.now(ZoneInfo("Australia/Melbourne")).date())
        selected = [r for r in results if plain(r["measure"]) == key
                    and (not args.age or args.age == r["age_years"])]
        if not selected:
            raise ValueError("No matching measure in report")
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=quarters[-1])
        meta.update(assessment_quarters=quarters, note=NOTE, total_rows=len(results),
                    returned=len(selected), paging_complete=True)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Melbourne time zone data required", provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify coverage tables: {exc}", provenance(URL, OWNER))


def main(argv):
    answer = run(argv)
    meta = answer["meta"]
    if "--json" in argv:
        print(json.dumps(answer, ensure_ascii=False))
    elif "error" in answer:
        print(answer["error"]["message"], URL, file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
        print(NOTE)
        print("Assessment quarters:", ", ".join(meta["assessment_quarters"]))
        print(meta["returned"], "of", meta["total_rows"], "rows")
        print("Age |", " | ".join(HEADINGS))
        for row in answer["results"]:
            print(row["cohort"], row["measure"], row["whole_population"],
                  row["aboriginal_and_torres_strait_islander_population"], sep=" | ")
    return answer.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
