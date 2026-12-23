#!/usr/bin/env python3
"""Read Services Australia's maximum fortnightly Age Pension rates before tax."""
import argparse
from datetime import date, datetime
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.servicesaustralia.gov.au"
URL = f"https://{HOST}/how-much-age-pension-you-can-get?context=22526"
OWNER = "Services Australia"
CREDIT = "© Commonwealth of Australia, Services Australia. CC BY 4.0 for covered material"
COLUMNS = {"single": "Single", "each": "Couple each", "combined": "Couple combined",
           "apart": "Couple apart due to ill health"}
COMPONENTS = {"normal": ["Maximum basic rate", "Maximum Pension Supplement", "Energy Supplement", "Total"],
              "transitional": ["Maximum rate", "Energy Supplement", "Total"]}
ADJUSTMENT = ("The Department of Social Services adjusts these rates every 20 March and 20 September. "
              "The amounts on this page are the maximum rates each fortnight.")
NOTICE = "Maximum amounts before tax. Individual payments depend on circumstances, income and assets."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def cells(row, tag):
    if row.tag != "tr" or len(row) != 5 or any(cell.tag != tag or "colspan" in cell.attrib
                                               or "rowspan" in cell.attrib for cell in row):
        raise ValueError("Unexpected Age Pension table layout")
    return [" ".join("".join(cell.itertext()).split()) for cell in row]


def dollars(value):
    if not re.fullmatch(r"\$(?:[1-9]\d{0,2}(?:,\d{3})*|0)(?:\.\d{2})?", value):
        raise ValueError("Missing or malformed AUD amount")
    return Decimal(value[1:].replace(",", ""))


def rates(section, schedule):
    intro, table = section.split("<table ")
    title = schedule.title() + " rates"
    if not intro.strip().startswith(f"{title}</h2>") or f"{title} of Age Pension before tax." not in intro:
        raise ValueError("Changed schedule or tax basis")
    note = None
    if schedule == "transitional":
        note, = re.findall(r"<p>(Some people who were getting part pensions on 19 September 2009[^<]+)</p>", intro)
    root = ET.fromstring("<table " + table.strip())
    if ([e.tag for e in root] != ["thead", "tbody"] or len(root[0]) != 1
            or cells(root[0][0], "th") != ["Per fortnight", *COLUMNS.values()]
            or any(e.tag not in ("table", "thead", "tbody", "tr", "th", "td", "a") for e in root.iter())):
        raise ValueError("Changed Age Pension columns")
    rows = [cells(r, "td") for r in root[1]]
    if [r[0] for r in rows] != COMPONENTS[schedule]:
        raise ValueError("Missing or changed pension component")
    records = []
    for i, (key, label) in enumerate(COLUMNS.items(), 1):
        amounts = {r[0]: r[i] for r in rows}
        if sum(dollars(r[i]) for r in rows[:-1]) != dollars(amounts["Total"]):
            raise ValueError("Components disagree with published total")
        records.append(dict(schedule=schedule, category=key, heading=label, amounts_aud=amounts, note=note))
    return records


def parse(page, today):
    if ("</html>" not in page or ADJUSTMENT not in page or page.count("<table ") != 2
            or re.search(r"""rel=['"]next|load more|\ufffd""", page, re.I)):
        raise ValueError("Incomplete or unexpected Age Pension page")
    stamp, = re.findall(r"Page last updated: (\d{1,2} \w+ \d{4})\.", page)
    modified, = re.findall(r'"dateModified": "([^"]+)"', page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    adjustment = max(d for d in (date(today.year-1, 9, 20), date(today.year, 3, 20),
                                 date(today.year, 9, 20)) if d <= today)
    if updated != datetime.strptime(modified, "%Y-%m-%dT%H:%M:%S%z").date() or not adjustment <= updated <= today:
        raise ValueError("Page date inconsistent or older than the latest scheduled adjustment")
    _, normal, transitional, _ = re.split(r'<h2 id="a[123]">', page)
    return rates(normal, "normal") + rates(transitional, "transitional"), updated.isoformat()


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--schedule", choices=COMPONENTS)
    parser.add_argument("--category", choices=COLUMNS, help="each and combined are separate couple columns")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=700_000)
        rows, updated = parse(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        selected = [r for r in rows if (not args.schedule or r["schedule"] == args.schedule)
                    and (not args.category or r["category"] == args.category)]
        meta = provenance(URL, OWNER, licence=CREDIT, latest_data=updated)
        meta.update(currency="AUD", period="Per fortnight", total=len(rows), returned=len(selected),
                    paging_complete=True, adjustment=ADJUSTMENT, notice=NOTICE)
        return result_envelope(selected, meta)
    except (ValueError, ET.ParseError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify pension tables: "}
        return error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, URL)
        print("Page updated {latest_data} | retrieved {retrieved_at} | {returned} of {total} columns".format(**m))
        print("AUD per fortnight.", NOTICE)
        for r in data["results"]:
            print(r["schedule"].title(), r["heading"], sep=" | ")
            print("  " + " | ".join(f"{key} {value}" for key, value in r["amounts_aud"].items()))
        if data["results"][-1]["note"]:
            print(data["results"][-1]["note"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
