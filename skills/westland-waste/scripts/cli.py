#!/usr/bin/env python3
"""Read Westland's published waste site hours or waste management fees."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import empty_page
import nzfetch

HOST = "www.westlanddc.govt.nz"
HOURS = f"https://{HOST}/waste-and-recycling/transfer-stations/"
FEES = f"https://{HOST}/your-council/plans-policies-and-bylaws/fees-and-charges/"
OWNER = "Westland District Council"
LICENCE = "Council copyright. Personal, informational and non-commercial use only unless written permission obtained."
ZONE = "Pacific/Auckland"
SITES = {"Hokitika": 1, "Kumara": 2, "Ross": 2, "Harihari": 2, "Whataroa": 2,
         "Franz Josef": 7, "Fox Glacier": 2, "Haast": 2}
SECTIONS = [
    ("Hokitika Transfer Station", "Refuse Site Gate Fees", "General Waste"),
    ("Green Waste",), ("Other",), ("Non Weighbridge Sites", "Uncompacted General Waste"),
    ("Uncompacted Green Waste",), ("All Sites: Other Items",), ("Rubbish & recycling receptacles",),
]
COUNTS = [2, 3, 1, 8, 4, 4, 3]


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split()).replace(" .", ".")


def hours(page, query):
    intro, section = page.split("Transfer station locations and hours</h2>")
    section = section.split("</section>")[0]
    holiday, = re.findall(r'<p>([^<]*opening times during public holidays.*?</a>\.)</p>', intro, re.S)
    holiday_url, = re.findall(r'href="(https://www.facebook.com/westlanddistrictcouncil/)"', holiday)
    groups = re.findall(r'<div class="text">(.+?)</div>', section, re.S)
    if len(groups) != 3 or section.count("<h3") != len(SITES):
        raise ValueError("Unexpected site groups")
    rows = []
    for group, names in zip(groups, (["Hokitika"], ["Kumara", "Ross", "Harihari"],
                                     ["Whataroa", "Franz Josef", "Fox Glacier", "Haast"])):
        parts = re.split(r"<h3>(.*?)</h3>", group, flags=re.S)
        if len(parts) != len(names) * 2 + 1:
            raise ValueError("Unexpected location count")
        for place, heading, body in zip(names, parts[1::2], parts[2::2]):
            site = clean(heading)
            lines = [clean(s) for s in re.split(r"</p>|<br\s*/?>", body) if clean(s)]
            n = SITES[place]
            schedule = lines[1:n + 1]
            if not site.startswith(place + " ") or len(schedule) != n or not re.search(r"\b(Road|Avenue|Street|Highway)\b", lines[0]):
                raise ValueError("Missing address or hours")
            if place == "Fox Glacier" and ("Mobile Recycling" not in site or "temporary" not in lines[0]):
                raise ValueError("Changed temporary site")
            for i, line in enumerate(schedule):
                if place == "Franz Josef" and i in (0, 3):
                    if not line.startswith("Winter Hours (" if i == 0 else "Summer Hours (") or not line.endswith(")"):
                        raise ValueError("Missing season dates")
                elif not re.fullmatch(r"(?:7 days a week|(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)days?):? "
                                      r"(?:1[0-2]|[1-9])(?:\.[0-5]\d)?[ap]m – (?:1[0-2]|[1-9])(?:\.[0-5]\d)?[ap]m", line):
                    raise ValueError("Unrecognised day or hours")
            if place != names[-1] and len(lines) != n + 1:
                raise ValueError("Extra site notes")
            rows.append(dict(site=site, address=lines[0], hours=schedule))
        notes = " | ".join(x for x in lines[n+1:] if x.strip("-"))
        checks = (["Green Waste", "not accepted", "E-waste", "What is accepted?", "What is not accepted?", "Mobile phones"]
                  if len(names) == 1 else ["These transfer stations accept", "tyres"])
        if not all(s in notes for s in checks):
            raise ValueError("Incomplete acceptance notes")
        for row in rows[-len(names):]:
            row["group_notes"] = notes
    selected = [r for r in rows if query is None or plain(query) in plain(r["site"])]
    if not selected or (query is not None and not plain(query)):
        raise Invalid("No matching waste site. Try a town name.")
    return selected, dict(total=len(rows), holiday_notice=clean(holiday), holiday_url=holiday_url,
                          warning="Regular hours only. Page date, holidays, closures and live acceptance unknown. "
                                  "Group notes cannot confirm individual sites, especially mobile recycling and landfill.")


def fees(page, today):
    (first, last), = re.findall(r"Fees and charges for each activity from ([^<]+?) - ([^<]+?) are listed below", page)
    start, end = [datetime.strptime(s, "%d %B %Y").date() for s in (first, last)]
    gst = "ALL FEES AND CHARGES ARE GST INCLUSIVE UNLESS OTHERWISE STATED"
    if not start <= today <= end or gst not in page:
        raise ValueError("Outside fee period or missing GST conditions")
    block, = [b for b in re.findall(r'<div class="text">(.*?)</div>', page, re.S) if "Refuse Site Gate Fees" in b]
    before, table, after = re.split(r"<table\b[^>]*>|</table>", block)
    rules = clean(before)
    if clean(after) or not all(k in rules for k in ("levy", "included", "non-standard loads", "Conversion Factors")):
        raise ValueError("Missing or changed gate fee rules")
    raw = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if len(raw) != table.count("<tr") or len(raw) != 36:
        raise ValueError("Waste fee table length changed")
    cells = []
    for tr in raw:
        values = [clean(v) for v in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S)]
        if len(values) != tr.count("<td") or not values or not values[0]:
            raise ValueError("Missing fee cells")
        cells.append([v for v in values if v])
    rows = []
    for i, headings in enumerate(SECTIONS):
        for heading in headings:
            if cells.pop(0) != [heading]:
                raise ValueError("Changed fee section")
        section = SECTIONS[0][0] if i < 3 else SECTIONS[3][0] if i < 5 else headings[0]
        for _ in range(COUNTS[i]):
            item, charge = cells.pop(0)
            if "loads" in item and not re.search(r"[<>] 0\.5m3", item):
                raise ValueError("Check load thresholds")
            if not re.fullmatch(r"\$\d+(?:\.\d{2})?|Free", charge):
                raise ValueError("Unrecognised waste fee")
            rows.append(dict(section=section, group=headings[-1], item=item, charge=charge))
        if i == 3:
            footnote, = cells.pop(0)
            if not footnote.startswith("*Taken to Hokitika") or "glass" not in footnote:
                raise ValueError("Missing trailer footnote")
    if cells:
        raise ValueError("Unparsed fees")
    return rows, dict(total=len(rows), latest_data=f"{start.isoformat()}/{end.isoformat()}", currency="NZD",
                      tax=gst, conditions=rules, trailer_note=footnote,
                      warning="Listed charges only. Keep the printed units, exceptions and footnotes. "
                              "No site-to-tariff mapping, levy verification or total. Do not infer prices at unlisted load boundaries.")


def lookup(mode, query=None):
    if mode == "fees" and query is not None:
        raise Invalid("--site only filters hours")
    url = HOURS if mode == "hours" else FEES
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_500_000, same_page=True)
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete source")
    empty_page.no_next_page(page)
    rows, info = hours(page, query) if mode == "hours" else fees(page, datetime.now(NZ).date())
    meta = provenance(url, OWNER, licence=LICENCE)
    meta.update(info, returned=len(rows), timezone=ZONE, paging_complete=True)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=("hours", "fees"))
    parser.add_argument("--site", help="part of site name for hours")
    parser.add_argument("--json", action="store_true")
    url = HOURS
    try:
        args = parser.parse_args(argv)
        url = FEES if args.mode == "fees" else HOURS
        data = lookup(args.mode, args.site)
    except (ValueError, KeyError, IndexError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        data = error_envelope(code, f"Waste details unknown. {exc}", provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(url, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, url, "retrieved", meta["retrieved_at"], "| period", meta.get("latest_data", "unknown"))
        print(f"{meta['returned']}/{meta['total']} | {ZONE} | one page complete |", meta["warning"])
        if args.mode == "hours":
            print(meta["holiday_notice"], meta["holiday_url"])
            for row in data["results"]:
                print(row["site"], row["address"], *row["hours"], row["group_notes"], sep=" | ")
        else:
            print("NZD", meta["tax"], meta["conditions"], meta["trailer_note"], sep="\n")
            for row in data["results"]:
                print(*dict.fromkeys([row["section"], row["group"]]), row["item"], row["charge"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
