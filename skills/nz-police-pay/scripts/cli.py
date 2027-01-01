#!/usr/bin/env python3
"""Read the annual pay examples on New Zealand Police's recruitment site."""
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
import nzfetch
from nztime import NZ

URL = "https://www.newcops.govt.nz/about-the-job/pay-benefits"
OWNER = "New Zealand Police"
CREDIT = "Copyright New Zealand Police. No open licence found."
NOTICE = ("Annual NZD recruitment examples. Pay effective date unknown. "
          "Confirm with Police before relying on them. Omitted components are unlisted.")
STAGES = ("training", "first-year", "fifth-year")
HEADINGS = (
    r"During your ([1-9]\d?) weeks training at the Royal NZ Police College, you'll be paid:",
    "In your first year out of college, you'll get an annual salary of:",
    "The average annual salary for an officer working in their fifth year is:",
)
MONEY = r"\$([1-9]\d{0,2}(?:,\d{3})?\.00)"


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


def modified(page):
    script, = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    graph = json.loads(script)["@graph"]
    node, = [v for v in graph if v.get("@type") == "WebPage" and v.get("url") == URL]
    raw = node["dateModified"]
    # fromisoformat normalises invalid offset minutes, shifting the reported instant.
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-](?:[01]\d|2[0-3]):?[0-5]\d", raw):
        raise ValueError("Invalid page timestamp or UTC offset")
    if raw[-3] != ":":  # Python 3.10 accepts +13:00 but not +1300.
        raw = raw[:-2] + ":" + raw[-2:]
    stamp = datetime.fromisoformat(raw)
    if stamp.tzinfo is None or stamp > datetime.now(NZ):
        raise ValueError("Invalid page timestamp")
    return stamp.astimezone(NZ).isoformat()


def clean(fragment):
    text = html.unescape(re.sub(r"</?strong>", "", fragment)).replace("’", "'")
    return " ".join(text.split())


def dollars(raw):
    return int(raw[:-3].replace(",", ""))


def parse_slide(stage, slide):
    number = STAGES.index(stage) + 1
    if re.findall(r'carousel-slide-number">(\d+/\d+)</span>', slide) != [f"{number}/{len(STAGES)}"]:
        raise ValueError("Changed carousel sequence")
    heading, = re.findall(r'<h4 class="tracking-org-insights__slide-heading">(.*?)</h4>', slide, re.S)
    title = re.fullmatch(HEADINGS[number-1], clean(heading))
    if not title:
        raise ValueError("Changed heading or pay basis")
    body, total = re.findall(r'<p class="tracking-org-insights__slide-content">(.*?)</p>', slide, re.S)
    lines = [clean(s) for s in re.split(r"<br\s*/?>", body)]
    training = stage == "training"
    patterns = [
        ("salary", "Annual Salary: " + MONEY if training else
         "Salary: " + MONEY + r" \+ ([1-9]\d?)% Operational Shift Allowance"),
        ("superannuation_subsidy", "Superannuation subsidy: " + MONEY),
        ("insurance_subsidy", "Insurance subsidy: " + MONEY),
    ]
    if not training:
        patterns.append(("pct_payment", "PCT payment: " + MONEY))
    parts = {}
    row = dict(stage=stage, average=stage == "fifth-year", annual_nzd=parts)
    if training:
        row["training_weeks"] = int(title[1])
    for (field, pattern), line in zip(patterns, lines, strict=True):
        match = re.fullmatch(pattern, line)
        if not match:
            raise ValueError("Missing or changed " + field)
        parts[field] = dollars(match[1])
        if match.lastindex == 2:
            row["additional_operational_shift_allowance_percent"] = int(match[2])
    label = "Total per year" if training else "Regular income"
    qualifier = "" if training else r" \(shift allowance is additional\)"
    published = re.fullmatch(label + ": " + MONEY + qualifier, clean(total))
    if not published or dollars(published[1]) != sum(parts.values()):
        raise ValueError("Check published total and scope")
    parts["total_per_year" if training else "regular_income"] = dollars(published[1])
    return row


def parse(page):
    if "</html>" not in page or "<h1>Pay and Benefits</h1>" not in page:
        raise ValueError("Incomplete pay page")
    stamp = modified(page)
    slides = page.split('<article class="news-article__carousel-slide"')[1:]
    if len(slides) > len(STAGES) or re.search(r'carousel-slide-number">\d+/[4-9]\d*<', page):
        raise ValueError("Check for new pay stages")
    rows, skipped = [], []
    for i, stage in enumerate(STAGES, 1):
        try:
            slide, = [s for s in slides if f'aria-label="slide {i}"' in s]
            block, end, _ = slide.partition("</article>")
            if not end:
                raise ValueError("Unclosed slide")
            rows.append(parse_slide(stage, block))
        except ValueError:
            skipped.append(stage)
    return stamp, rows, skipped


def benefits(page):
    """Keep the typical officer roster and leave wording separate from the pay examples."""
    details = {}
    shifts = re.findall(r"<h4>There are usually three shifts</h4>\s*<ul>(.*?)</ul>", page, re.S)
    if len(shifts) == 1:
        times = re.findall(r"<li>(.*?)</li>", shifts[0], re.S)
        clock = r"(?:[1-9]|1[0-2]):[0-5]\d[ap]m"
        if (len(set(times)) == len(re.findall(r"<li\b", shifts[0], re.I)) == 3
                and all(re.fullmatch(f"{clock} to {clock}", t) for t in times)):
            details["usual_officer_shifts"] = times
    leave = re.findall(r"<p>(Police Officers typically accrue [^<]+)</p>", page)
    if len(leave) == 1:
        note = clean(leave[0])
        if "\ufffd" not in note and "paid leave" in note and "public holidays" in note:
            details["officer_leave_note"] = note
    return details


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--stage", type=lambda s: plain(s).replace(" ", "-"), choices=STAGES)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.newcops.govt.nz"}, timeout=16,
                                            max_bytes=1500000, expect_json=False)
        if final != URL:
            raise ValueError("Redirected pay page")
        page = re.sub(r"<!--.*?(?:-->|\Z)", "", raw.decode("utf-8"), flags=re.S)
        stamp, rows, skipped = parse(page)
        results = [r for r in rows if args.stage is None or args.stage == r["stage"]]
        meta = provenance(URL, OWNER, licence=CREDIT, latest_data=stamp)
        meta.update(**benefits(page), notice=NOTICE, timezone="Pacific/Auckland", pay_effective_date=None,
                    total=len(STAGES), returned=len(results), skipped=skipped, skipped_count=len(skipped),
                    paging_complete=True, partial=bool(skipped))
        if not results:
            return error_envelope(6, "Requested pay examples unavailable or changed", meta)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify New Cops pay page: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", []), file=sys.stderr)
    else:
        print(CREDIT, URL, "retrieved", m["retrieved_at"])
        print("Page modified", m["latest_data"], "|", m["returned"], "of", m["total"], "stages.", NOTICE)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["stage"], "(average)" if row["average"] else "")
            if "training_weeks" in row:
                print("Training length", row["training_weeks"], "weeks. Figures are annual.")
            for key, amount in row["annual_nzd"].items():
                print(key.replace("_", " ").replace("pct", "PCT"), f"NZD {amount:,}")
            if "additional_operational_shift_allowance_percent" in row:
                print("Additional operational shift allowance",
                      f"{row['additional_operational_shift_allowance_percent']}%")
        if "usual_officer_shifts" in m:
            print("Usual officer shifts:", ", ".join(m["usual_officer_shifts"]))
        if "officer_leave_note" in m:
            print(m["officer_leave_note"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
