#!/usr/bin/env python3
"""Read fare tables and conditions for South Canterbury Metro services."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

HOST = "timaru.metroinfo.co.nz"
BASE = f"https://{HOST}"
OWNER = "Metro Timaru"
LICENCE = "Metro copyright. Personal, informational and non-commercial use only unless written permission is granted."
SERVICES = {
    "myway": ("/fares/", "MyWay by Metro fares and payments", ["Fare type", "Fares"],
              {"Adult* (aged 19+)", "Children (5-18 years inclusive)", "Children under 5",
               "Community Services Card holders"}),
    "school": ("/our-services/school-service/", "Timaru Schools", ["Fare type", "Cash", "Metrocard"],
               {"Child under 5", "Child aged 5 to 18", "Adult aged 19+"}),
    "temuka": ("/our-services/temuka/", "Temuka via Washdyke", ["Temuka - Timaru fares", "Metrocard", "Cash"],
               {"Adult", "Child (5-18 years inclusive)", "Community Services Card"}),
}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def conditions(service, body):
    paragraphs = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S)]
    if service == "school":
        starts = ("These services will run",)
    elif service == "temuka":
        starts = ("Buses travel", "With their Metrocard", "Children under 5 travel", "Some concessions",
                  "Community Services Card holders", "Children -", "SuperGold cardholders")
    else:
        starts = ("* SuperGold", "If you've booked", "If you've selected", "Cash is", "SuperGold cardholders",
                  "Set up your account", "Community Connect makes",
                  "Children and teenagers", "Children under-5")
    notes = []
    for prefix in starts:
        matches = [p for p in paragraphs if p.startswith(prefix)]
        if len(matches) != 1:
            raise ValueError(f"Missing or changed conditions for {service}")
        notes.append(matches[0])
    return notes


def parse(page, service):
    _, title, columns, groups = SERVICES[service]
    body, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    if ("</html>" not in page or "\ufffd" in page
            or re.search(r"\b(?:load more|next page|fare changes?|20[0-9]{2})\b", clean(body), re.I)):
        raise ValueError("Check page completeness and dated notices")
    empty_page.no_next_page(page)
    h1, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", body, re.S)
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", body, re.S)
    if clean(h1) != title or len(tables) != body.count("<table"):
        raise ValueError("Changed service page")
    table, = [t for t in tables if "fare" in clean(t).casefold()]
    if re.search(r"rowspan|colspan", table, re.I):
        raise ValueError("Merged fare cells")
    header, *rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    heads = [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", header, re.S)]
    if (heads != columns or len(rows) + 1 != table.count("<tr")
            or len(rows) * len(columns) != table.count("<td")):
        raise ValueError("Changed fare columns")
    results = []
    for row in rows:
        group, *prices = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if (len(prices) + 1 != len(columns)
                or any(not re.fullmatch(r"\$[0-9]+\.[0-9]{2}|Free|N/A", p) for p in prices)
                or clean(row) != " ".join([group, *prices])):
            raise ValueError("Changed fare row")
        results.append(dict(fare_type=group, prices=dict(zip(heads[1:], prices))))
    if len(groups) != len(results) or {r["fare_type"] for r in results} != groups:
        raise ValueError("Incomplete or changed fare groups")
    return results, conditions(service, body)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("service", choices=SERVICES)
    parser.add_argument("--json", action="store_true")
    url = BASE + SERVICES["myway"][0]
    try:
        args = parser.parse_args(argv)
        url = BASE + SERVICES[args.service][0]
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=750_000, same_page=True)
        rows, notes = parse(page, args.service)
        warning = "Undated fare table. Effective dates, individual eligibility and live service unknown."
        if args.service == "temuka":
            warning += " Check preschool Metrocard conditions with Metro. Off-peak rules do not imply service."
            if "under 18" in " ".join(notes):
                warning += " The table includes age 18 but the note says under 18. Confirm eligibility with Metro."
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(service=args.service, latest_data=None, total=len(rows), returned=len(rows), paging_complete=True,
                    conditions=notes, warning=warning, currency="NZD", timezone="Pacific/Auckland")
        data = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        data = error_envelope(code, f"Cannot verify fares. {exc}", provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(url, data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, url, "retrieved", meta["retrieved_at"])
        print(meta["total"], "rows | complete fare table | NZD | Pacific/Auckland |", warning)
        for row in rows:
            print(row["fare_type"], *(f"{k} {v}" for k, v in row["prices"].items()), sep=" | ")
        print(*notes, sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
