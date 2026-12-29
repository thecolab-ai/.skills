#!/usr/bin/env python3
"""Read station hours, access notes and council waste charges for New Plymouth District."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "New Plymouth District Council"
URL = "https://www.npdc.govt.nz/zero-waste/recycling-and-rubbish-collection/transfer-stations/"
CREDIT = "© New Plymouth District Council. Personal, informational and non-commercial use only."
WARNING = ("Regular hours only. Hours update date and current opening unknown. NPDC charges exclude "
           "Enviro NZ. A fee does not imply acceptance. Keep vehicle and waste restrictions with prices. "
           "Dashes and blank cells mean unknown. Waiver eligibility unknown.")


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


def text(value):
    value = value.replace("<sup>3</sup>", "³")
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def address_key(value):
    value = plain(value).replace(",", " ").replace(".", "")
    value = re.sub(r"\brd\b", "road", value)
    return " ".join(re.sub(r"\bst\b", "street", value).split())


def matches(row, query):
    place = plain(row["station"])
    if query in (place, place + " transfer station"):
        return True
    street = address_key(row["address"].split(",")[0])
    return address_key(query) in (street, re.sub(r"^\d+\w* ", "", street), address_key(row["address"]))


def stations(page, skipped):
    blocks = page.split('<div class="accordion-item"')[1:]
    if not blocks or len(blocks) != page.count('class="btn accordion-trigger"'):
        raise ValueError("Incomplete station list")
    rows = []
    names = []
    keys = set()
    for block in blocks:
        (key, name), = re.findall(r'id="(\w+)_button" class="btn accordion-trigger" '
                                  r'aria-controls="\1_panel"[^>]*>([^<]+) Transfer Station\s*</button>', block)
        if key in keys:
            raise ValueError("Duplicate station panel ID")
        keys.add(key)
        panel, = re.findall(rf'<div id="{key}_panel" class="accordion-content" '
                            rf'aria-labelledby="{key}_button"[^>]*>.*?<div class="rte [^"]*">(.*?)</div>',
                            block, re.S)
        name = text(name)
        names.append(plain(name))
        try:
            rows.append(station_details(name, panel))
        except ValueError:
            skipped.append(name)
    if len(set(names)) != len(names) or "new plymouth" not in names or not rows:
        raise ValueError("Missing or duplicate stations")
    return rows, [name for name in names if name != "new plymouth"]


def station_details(name, panel):
    parts = [text(p) for p in re.findall(r"<p>(.*?)</p>", panel, re.S)]
    hours, = [v for v in parts if v.startswith("Open ")]
    closed, = [v for v in parts if v.startswith("Closed ")]
    address, = [v for v in parts if v.startswith("Address: ")]
    if (not name or plain(name) not in plain(address) or not re.search(r"\dpm", hours)
            or len(parts) != panel.count("<p") or len(parts) != panel.count("</p>")
            or " ".join(parts) != text(panel)):
        raise ValueError("Incomplete station details")
    notes = [v for v in parts if v not in (hours, closed, address)]
    private = plain(name) == "new plymouth"
    required = ("operated by Enviro NZ", "prices differ", "Christmas Day") if private else (
        "Closed all public holidays", "light vehicles", "E-Waste is not accepted")
    details = plain(text(panel))
    if not all(plain(term) in details for term in required):
        raise ValueError("Missing holiday or site restrictions")
    if plain(name) == "tongaporutu" and not all(plain(s) in details for s in (
            "does not accept green waste", "No EFTPOS", "After hours:")):
        raise ValueError("Unverified Tongaporutu restrictions")
    return dict(station=name, operator="Enviro NZ" if private else OWNER, hours=hours,
                closed=closed, address=address.removeprefix("Address: "), notes=notes)


def charges(table, skipped):
    blocks = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (len(blocks) < 2 or len(blocks) != table.count("<tr") or len(blocks) != table.count("</tr>")
            or re.search(r"rowspan", table, re.I)):
        raise ValueError("Incomplete charges table")
    rows = []
    counts = Counter()
    for i, block in enumerate(blocks):
        tag = "td" if i else "th"
        cells = [text(c) for c in re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", block, re.S)]
        columns_ok = (len(cells) == len(re.findall(r"<t[dh]\b", block)) == 3
                      and not re.search("colspan", block, re.I))
        if i == 0:
            if not columns_ok or cells != ["Vehicle or load type", "Landfill", "Green waste"]:
                raise ValueError("Changed charge headings")
            continue
        # Count named rows even when their prices cannot be read.
        label = cells[0] if cells and not cells[0].startswith("$") else ""
        if label:
            counts[label] += 1
        if not columns_ok or not label:
            skipped.append(f"Fee row {i} {label}".strip())
            continue
        load, landfill, green = cells
        pattern = r"\$\d+(?:\.\d{2})?(?: per (?:bag|item|m³))?|No charge|Not accepted"
        if (not re.fullmatch(pattern, landfill)
                or green not in ("", "-") and not re.fullmatch(pattern, green)
                or (landfill == "Not accepted" or "per bag" in landfill) and not green.startswith("$")):
            skipped.append(load)
            continue
        rows.append(dict(load=load, landfill=landfill, green_waste=green or None))
    skipped.extend("Duplicate " + r["load"] for r in rows if counts[r["load"]] > 1)
    unique = [r for r in rows if counts[r["load"]] == 1]
    if not unique:
        raise ValueError("No verifiable load types")
    return unique


def parse(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    if ("</html>" not in page or "\ufffd" in page
            or re.search(r"""\brel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b|[?&](?:amp;)?page=\d|"""
                         r"""\bhref\s*=\s*['"]?(?:[^'"<>\s]*/)?page/\d+\b""", page, re.I)):
        raise ValueError("Incomplete or paged directory")
    skipped = []
    rows, council = stations(page, skipped)
    safety, = re.findall(r"<p>(For safety, [^<]+)</p>", page)
    holiday, = re.findall(r"<h3>Public holiday opening hours</h3>(.*?)</div>", page, re.S)
    green, = re.findall(r"<p>(Green waste collected at transfer stations.*?based on the volume\.)</p>", page, re.S)
    if "actual and observed dates" not in text(holiday) or "Enviro NZ" not in text(holiday) or "<li>" not in green:
        raise ValueError("Incomplete holiday or green waste notice")
    intro, exclusions, suffix = re.split(r"</?ul>", green)
    items = [text(item) for item in re.findall(r"<li>(.*?)</li>", exclusions, re.S)]
    if not all(items) or len(items) != exclusions.count("<li") or " ".join(items) != text(exclusions):
        raise ValueError("Incomplete green waste exclusions")
    green_notes = "\n".join([text(intro), *("- " + item for item in items), text(suffix)])
    (scope, table), = re.findall(r"<h2>Charges</h2>\s*<p>(.*?)</p>\s*<table\b[^>]*>(.*?)</table>", page, re.S)
    scope = text(scope)
    (names, period), = re.findall(r"NPDC-operated transfer stations at (.+?) for the (\d{4}/\d{2}) year", scope)
    if sorted(map(plain, re.split(r", | and ", names))) != sorted(council) or "Enviro NZ" not in scope:
        raise ValueError("Fee scope does not match council stations")
    start = today.year if today.month >= 7 else today.year - 1
    if period != f"{start}/{(start + 1) % 100:02d}":
        raise ValueError(f"Schedule {period} outside current July to June year")
    meta = provenance(URL, OWNER, licence=CREDIT, latest_data=period)
    meta.update(total=len(rows) + len(skipped), paging_complete=True, timezone="Pacific/Auckland", notice=WARNING,
                safety=safety, public_holidays=text(holiday), green_waste_notes=green_notes)
    if skipped:
        meta.update(skipped=skipped, skipped_count=len(skipped))
    skipped_fees = []
    schedule = dict(scope=scope, currency="NZD", fees=charges(table, skipped_fees))
    if skipped_fees:
        schedule.update(skipped=skipped_fees, skipped_count=len(skipped_fees))
    if "Can I get the charges waived?" in page:
        section, = re.findall(r"<h3>Can I get the charges waived\?\s*</h3>(.*?)</div>", page, re.S)
        intro, = re.findall(r"<p>(.*?)</p>", section, re.S)
        criteria = [text(item) for item in re.findall(r"<li\b[^>]*>(.*?)</li>", section, re.S)]
        if (len(criteria) != 3 or not all(criteria) or "prior" not in text(intro)
                or " ".join([text(intro), *criteria]) != text(section)):
            raise ValueError("Incomplete waiver conditions")
        schedule["waiver"] = dict(notice=text(intro), criteria=criteria)
    return rows, meta, schedule


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--station", help="place, full station name or street, e.g. Colson Rd")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        query = plain(args.station)
        if args.station is not None and not query:
            raise Invalid("Supply a station or omit --station")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.npdc.govt.nz"}, timeout=15, max_bytes=1000000)
        if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Unexpected source redirect")
        page = raw.decode("utf-8")
        rows, meta, schedule = parse(page, nztime.now().date())
        if args.station is not None:
            rows = [r for r in rows if matches(r, query)]
            if not rows and meta.get("skipped"):
                return error_envelope(6, "Cannot verify station. Skipped " + ", ".join(meta["skipped"]), meta)
            if not rows:
                raise Invalid("No matching transfer station. Omit --station to list names.")
        meta["returned"] = len(rows)
        if any(r["operator"] == OWNER for r in rows):
            meta["council_schedule"] = schedule
        return result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        message = f"Cannot verify transfer station data. {exc}"
        if isinstance(exc, Invalid):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
            message = f"Network error. {exc}"
        return error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(CREDIT, URL, "retrieved", meta["retrieved_at"])
        print("{returned} of {total} stations | Pacific/Auckland | council fee year {latest_data}".format(**meta))
        print(WARNING, meta["safety"], meta["public_holidays"], meta["green_waste_notes"], sep="\n")
        if meta.get("skipped"):
            print("Skipped stations", meta["skipped_count"], *meta["skipped"], sep=" | ")
        for r in data["results"]:
            print(r["station"], r["operator"], r["address"], r["hours"], r["closed"], sep=" | ")
            print(*r["notes"], sep="\n")
        if "council_schedule" in meta:
            schedule = meta["council_schedule"]
            print(schedule["scope"], "Load | Landfill NZD | Green waste NZD", sep="\n")
            if schedule.get("skipped"):
                print("Skipped fees", schedule["skipped_count"], *schedule["skipped"], sep=" | ")
            for fee in schedule["fees"]:
                print(fee["load"], fee["landfill"], fee["green_waste"] or "unknown", sep=" | ")
            if "waiver" in schedule:
                waiver = schedule["waiver"]
                print("Waiver criteria", waiver["notice"], *waiver["criteria"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
