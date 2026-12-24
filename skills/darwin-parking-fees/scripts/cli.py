#!/usr/bin/env python3
"""Read City of Darwin standard on-street and off-street parking fees."""
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

ROOT = "https://www.darwin.nt.gov.au/resident-services/parking"
OWNER = "City of Darwin"
WARNING = "Standard rates only. Effective date, temporary changes and live access unknown."
MONEY = r"\$[0-9]+\.[0-9]{2}"
TIME = r"(?:1[0-2]|[1-9])(?:[.:][0-5]\d)?[ap]m"
SPAN = TIME + " - " + TIME


class Invalid(ValueError):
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


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", fragment)).split())


def lines(cell):
    return [" ".join("".join(p.itertext()).split()) for p in cell if "".join(p.itertext()).strip()]


def field(cell):
    return " ".join(lines(cell))


def table(page):
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete parking schedule")
    empty_page.no_next_page(page)
    raw, = re.findall(r"<table\b.*?</table>", page, re.S)
    body, = ET.fromstring(raw.replace("&nbsp;", " "))
    if body.tag != "tbody" or not len(body):
        raise ValueError("Missing fee schedule")
    for row in body:
        if row.tag != "tr" or any(c.tag != "td" or c.get("colspan", "1") != "1"
                                  or any(p.tag != "p" for p in c) for c in row):
            raise ValueError("Changed parking columns")
    return list(body)


def street(page):
    header, fees, limits, paid, tickets = table(page)
    if (list(map(field, header)) != ["", "Zone A", "Zone B", "Zone C"]
            or any(len(r) != 4 or any("rowspan" in c.attrib for c in r)
                   for r in (header, fees, limits, paid, tickets))
            or [field(r[0]) for r in (fees, limits, paid, tickets)] !=
               ["Fee", "Max time allowed", "Paid parking applies", "Other zones a valid ticket can be used"]):
        raise ValueError("Changed zone table")
    quarter, = re.findall(r"<h3>1/4P Free parking</h3>(.*?)<h2>Parking Payment</h2>", page, re.S)
    quarter = clean(quarter)
    if not all(s in quarter for s in ("15 minutes", "apply at all times", "Other zone tickets cannot be used")):
        raise ValueError("Changed quarter-hour terms")
    patterns = [MONEY + r" per hour \(weekdays\) " + MONEY + r" per hour \(Sat\)",
                MONEY + " per hour", MONEY + " per hour/ " + MONEY + " MAX all day"]
    rows, skipped = [], []
    for i, pattern in enumerate(patterns, 1):
        name = field(header[i])
        hours = "Mon - Fri " + SPAN + (" Sat " + SPAN if i == 1 else "")
        if (not re.fullmatch(pattern, field(fees[i])) or not re.fullmatch(hours, field(paid[i]))
                or not re.fullmatch(r"(?:[A-Za-z]+ \(\d+\) hours|All day \(" + SPAN + r"\))", field(limits[i]))
                or not re.fullmatch(r"Zones? [ABC](?:,[ABC])?(?: and [ABC]| only)", field(tickets[i]))):
            skipped.append(name)
            continue
        rows.append(dict(name=name, rates=lines(fees[i]), paid_period=field(paid[i]),
                         limit=field(limits[i]), ticket_valid_in=field(tickets[i])))
    return rows, skipped, [quarter, "Public holiday and promotional terms unknown on this page."], {}


def number(value):
    words = "zero one two three four five six seven eight nine ten eleven twelve".split()
    if value.isdecimal():
        return int(value)
    return words.index(value.casefold())


def offstreet(page):
    header, *body = table(page)
    if list(map(field, header)) != ["Location", "Parking Fee", "Paid parking applies", "Hours of Operation"]:
        raise ValueError("Changed off-street headings")
    before = clean(page.split("<table")[0])
    (total, garages), = re.findall(
        r"currently offers (\w+) Off-Street car parks, including (\w+) multi-storey", before)
    counts = dict(advertised_total=number(total), advertised_garages=number(garages))
    if not all(s in before for s in (
            "only valid for the car park you purchase it from or PayStay Zone",
            "up to the time you exit the carpark", "does not cover re-entry",
            "charged the full early bird rate", "cannot be used for On-Street parking",
            "FREE after hours, weekends and public holidays in all off-street parking locations")):
        raise ValueError("Changed off-street conditions")
    notes = ["Daily sessions apply only in the purchased car park or PayStay zone, never on street.",
             "Early bird charged in full even for shorter stays. Ends on exit that day. No re-entry.",
             "Council lists free after hours, weekends and public holidays but also overnight charges. "
             "Exact overnight terms unknown on this page. Keep the specific night rates with this note."]
    rows, skipped = [], []
    # The paid period for both garages spans six fee rows and a final empty row.
    first, second, garage, hourly, night, other, hourly2, night2, empty = body
    if ([len(r) for r in body] != [4, 4, 4, 1, 1, 3, 1, 1, 0]
            or [[c.get("rowspan", "1") for c in r] for r in body[:-1]] !=
            [["1"] * 4, ["1"] * 4, ["3", "1", "7", "3"], ["1"], ["1"], ["3", "1", "3"], ["1"], ["1"]]):
        raise ValueError("Changed off-street row groups")
    for index, group in enumerate((first, second), 1):
        names = lines(group[0])
        for pos, entry in enumerate(group[0], 1):
            if not "".join(entry.itertext()).strip():
                skipped.append(f"Unnamed surface car park in group {index}, row {pos}")
        if not len(group[0]) or field(group[3]):
            raise ValueError("Unexpected surface parking details")
        for name in names:
            if not name.endswith("Car Park") or not re.fullmatch(MONEY, field(group[1])) or not re.fullmatch(
                    "Monday to Friday " + SPAN, field(group[2])):
                skipped.append(name)
                continue
            rows.append(dict(name=name, rates=[field(group[1]) + " per day"], paid_period=field(group[2]),
                             opening_hours=None, max_height=None))
    for group, hour, overnight in ((garage, hourly, night), (other, hourly2, night2)):
        names = lines(group[0])
        name = names[0] if names else "Unnamed garage"
        rates = [field(group[1]), field(hour[0]), field(overnight[0])]
        opening = lines(group[-1])
        if (len(names) != 2 or not name.endswith("Multi-storey Car Park")
                or not re.fullmatch(r"\(Max Height - \d+\.\d+ meters\)", names[1])
                or not re.fullmatch(MONEY + r" Early Bird \(before " + TIME + r"\)", rates[0])
                or not re.fullmatch(MONEY + " per hour", rates[1])
                or not re.fullmatch(MONEY + r" Overnight\* Friday to Sunday Nights Free", rates[2])
                or not re.fullmatch("Monday to Friday " + SPAN, field(garage[2]))
                or len(opening) != 2 or "after hours vehicle release" not in opening[1] or "Fees Apply" not in opening[1]
                or not re.fullmatch("Sunday - Thursday " + SPAN + r"\. Friday - Saturday " + SPAN +
                                    "|" + SPAN + ", 7 days", opening[0])):
            skipped.append(name)
            continue
        rows.append(dict(name=name, rates=rates, paid_period=field(garage[2]), opening_hours=opening[0],
                         max_height=names[1], after_hours_release="Fees apply"))
    counts["table_garages"] = sum(len(row) > 1 and row[0].get("rowspan") == "3" for row in body)
    counts["count_mismatch"] = (counts["advertised_total"] != len(rows) + len(skipped)
                                or counts["advertised_garages"] != counts["table_garages"])
    return rows, skipped, notes, counts


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("schedule", choices=("on-street", "off-street"))
    parser.add_argument("--name", help="zone or car park name substring")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        term = plain(args.name)
        if args.name is not None and not term:
            raise Invalid("Supply a zone or car park name")
        url += "/" + args.schedule + "-parking-fees"
        page = nzfetch.fetch_text(url, allowed_hosts={"www.darwin.nt.gov.au"}, timeout=15, max_bytes=1_000_000, same_page=True)
        rows, skipped, conditions, counts = (street if args.schedule == "on-street" else offstreet)(page)
        if not rows or len({r["name"] for r in rows}) != len(rows):
            raise ValueError("Missing or repeated parking entries")
        matches = [r for r in rows if term in plain(r["name"])]
        meta = provenance(url, OWNER, latest_data="unknown")
        meta.update(schedule=args.schedule, currency="AUD", timezone="Australia/Darwin", conditions=conditions,
                    warning=WARNING, returned=len(matches), total=len(rows) + len(skipped), paging_complete=True,
                    partial=bool(skipped or counts.get("count_mismatch")), skipped=skipped,
                    skipped_count=len(skipped), **counts)
        if not matches:
            if meta["partial"]:
                return error_envelope(6, "No verified match in partial table. Prices unknown.", meta)
            return error_envelope(2, "No matching zone or car park. Prices unknown.", meta)
        return result_envelope(matches, meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(2 if isinstance(exc, Invalid) else 6, str(exc), provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" not in argv and m.get("count_mismatch"):
        print("Partial table. Council advertises {advertised_total} parks including {advertised_garages} "
              "garages. Table has {total} including {table_garages} garages.".format(**m), file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(f"{m['returned']} of {m['total']} entries, AUD, Australia/Darwin ACST")
        print(WARNING, *m["conditions"], sep="\n")
        if m["skipped_count"]:
            print("Partial, skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["name"], *row["rates"], sep=" | ")
            print("Paid period", row["paid_period"])
            if "limit" in row:
                print("Limit", row["limit"], "| Valid ticket usable in", row["ticket_valid_in"])
            else:
                print("Opening hours", row["opening_hours"] or "unknown", "| Height", row["max_height"] or "unknown")
                if "after_hours_release" in row:
                    print("After-hours release", row["after_hours_release"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
