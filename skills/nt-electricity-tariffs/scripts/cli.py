#!/usr/bin/env python3
"""Read Jacana Energy's Northern Territory residential or business electricity tariffs."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "jacanaenergy.com.au"
OWNER = "Jacana Energy"
ZONE = "Australia/Darwin"
PLANS = {
    "residential": ["Standard Residential", "Time of Use", "Prepayment", "Caravan park resident"],
    "business": ["Standard Business", "Time of Use Business", "Large Use Business",
                 "Public Benevolent Institutions (PBI) tariffs"],
}
PERIOD = r"Valid from (\d+ [A-Za-z]+ \d{4}) to (\d+ [A-Za-z]+ \d{4})\."
UNIT = "Unit price (per kilowatt hour)"
DAILY = "Fixed daily charge"


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def require(test):
    if not test:
        raise ValueError("Incomplete or changed Jacana tariff table or conditions")


def cells(table):
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    return [[clean(v) for v in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)] for row in rows]


def amount(text, suffix=" cents"):
    match = re.fullmatch(r"(\d+\.\d+)" + suffix, text)
    require(match and re.search("[1-9]", match[1]))
    return match[1]


def charges(table, tou, dash):
    rows = cells(table)
    require(rows[0] == ["", "ex GST", "inc GST"])
    labels = [UNIT + " – 9am-3pm daily", UNIT + " – all other times"] if tou else [UNIT]
    require([r[0] for r in rows[1:]] == labels + [DAILY])
    rates = []
    for label, ex, inc in rows[1:]:
        unit = "AUD cents/day" if label == DAILY else "AUD cents/kWh"
        if dash and label == DAILY and (ex, inc) == ("", "-"):
            rates.append(dict(label=label, unit=unit, ex_gst=None, inc_gst=None,
                              note="Blank and dash in source. Charge unknown."))
        else:
            rates.append(dict(label=label, unit=unit, ex_gst=amount(ex), inc_gst=amount(inc)))
    return rates


def solar(table):
    header, anytime, peak = cells(table)
    require(header == ["", "FiT in c/kwh GST applied to this rate for ABN holders registered for GST."])
    require(len(anytime) == len(peak) == 2 and anytime[0].startswith("Anytime FiT")
            and "rooftop solar" in anytime[0] and peak[0].startswith("Super FiT")
            and "rooftop solar and electronic interval (smart) meters from 3pm to 9pm daily" in peak[0])
    return dict(plan="Solar feed-in tariffs", valid_from=None, valid_to=None,
                note="Effective period unknown. GST applied for ABN holders registered for GST.",
                rates=[dict(label="Anytime FiT", condition="Rooftop solar", cents_per_kwh=amount(anytime[1], "")),
                       dict(label="Super FiT", condition="Rooftop solar and smart meter, 3pm to 9pm daily",
                            cents_per_kwh=amount(peak[1], ""))])


def parse(page, group, today):
    require("</html>" in page and 'rel="next"' not in page and "\ufffd" not in page)
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    block, rest = main.split(">Service charges</h2>")
    parts = re.split(r"<table\b[^>]*>(.*?)</table>", block, flags=re.S)
    require(len(parts) == 11 and "<table" in rest)
    intros = [clean(s) for s in parts[::2]]
    dates = re.findall(PERIOD, clean(block))
    require(len(dates) == (2 if group == "business" else 1) and len(set(dates)) == 1
            and re.search(PERIOD, intros[0]) and "Solar feed-in tariffs" in intros[4])
    start, end = [datetime.strptime(s, "%d %B %Y").date() for s in dates[0]]
    if not start <= today <= end:
        raise ValueError(f"Tariff period {start} through {end} excludes today in Darwin")
    plans = []
    for i, name in enumerate(PLANS[group]):
        before, condition = intros[i].split(name, 1)
        if i == 1:
            condition = re.sub(r"^\s*Best suited[^.]+\.\s*", "", condition)
            require("smart meter" in condition and "Best suited" not in condition)
        if group == "residential":
            if i == 0:
                require("164 kWh" in condition and "averaged over the billing period" in condition
                        and "standard business tariff" in condition)
            elif i == 2:
                require("prepayment meter" in condition)
            elif i == 3:
                require("commercial tariff" in condition)
        else:
            require(("less than 500 MWh", "less than 160 MWh", "500-750 MWh", "ACNC")[i] in condition)
            if i == 3:
                require("High voltage" in before and re.search(r"\$\d+\.\d+ \(including GST\) per day", before)
                        and "Standard Business or Large Use Business" in before and re.search(PERIOD, condition))
                plans.append(dict(plan="High voltage", condition=before.split("High voltage", 1)[1].strip(),
                                  valid_from=start.isoformat(), valid_to=end.isoformat()))
        plans.append(dict(plan=name, condition=condition.strip(), valid_from=start.isoformat(),
                          valid_to=end.isoformat(), rates=charges(parts[2*i+1], i == 1,
                                                                 group == "residential" and i >= 2)))
    plans.append(solar(parts[9]))
    return plans


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("group", choices=PLANS)
    parser.add_argument("--json", action="store_true", help="compact JSON")
    url = f"https://{HOST}/residential/pricing"

    def fail(code, message, retry=None):
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
        return code

    try:
        args = parser.parse_args(argv)
    except ValueError as exc:
        return fail(2, str(exc))

    url = f"https://{HOST}/{args.group}/pricing"
    try:
        page = nzfetch.fetch_text(url, timeout=12, max_bytes=1_000_000, allowed_hosts=[HOST])
        plans = parse(page, args.group, datetime.now(ZoneInfo(ZONE)).date())
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except (ValueError, IndexError, TypeError) as exc:
        return fail(6, f"Cannot verify {args.group} rates: {exc}")
    meta = provenance(url, OWNER, latest_data=plans[0]["valid_from"])
    meta.update(currency="AUD", timezone=ZONE, returned=len(plans), paging="one tariff page",
                notice="Published rates only. GST columns as printed. Solar period unknown. "
                       "Service fees and individual eligibility excluded.")
    print(json.dumps(result_envelope(plans, meta), indent=None if args.json else 2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
