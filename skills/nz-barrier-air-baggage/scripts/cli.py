#!/usr/bin/env python3
"""Read Barrier Air allowances, discretionary excess rates and equipment fees."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

ROOT = "https://www.barrierair.co.nz/"
URL = ROOT + "legal/terms-conditions/"
GROUPS = (("Great Barrier Island", "North Shore", "Tauranga", "Whitianga"), ("Kaitaia", "Kerikeri"))
PRICE = r"NZ\$([1-9]\d*(?:\.\d{2})?)"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", value)).split())


def only(pattern, source):
    value, = re.findall(pattern, source, re.S)
    return value


def luggage(page, skipped):
    # Compare the route groups in sections 1 and 4 to section 8's price bands.
    summary = only(r"1\. BAGGAGE (.*?) 2\. RESTRICTED ITEMS", page)
    carry = only(r"Every Barrier Air fare includes a carry-on baggage allowance of (\d+)kg", summary)
    infant = only(r"Infants travelling free of charge do not have a luggage allowance\.", summary)
    clause = (r"(\d+)kg checked-in baggage \(Great Barrier Island, North Shore, Tauranga & Whitianga flights\),? "
              r"or (\d+)kg checked-in baggage \(Kaitaia & Kerikeri flights\)")
    weights = only("Each Premium and Economy ticket includes " + clause, summary)
    fare_weights = [only(fare + r" BAGGAGE : Ticket includes " + clause, page.replace(" Kg", "kg"))
                    for fare in ("PREMIUM", "ECONOMY")]
    seat = only(r"SEAT ONLY BAGGAGE : (.*?) NO CHANGES", page)
    if seat != f"{carry}kg carry on ONLY. Over {carry}kg - charged full excess rate and bag checked in":
        raise ValueError
    policy = only(r"8\. LUGGAGE POLICY (.*?) 9\. FREIGHT/LARGE ITEMS/ANIMALS", page)
    parts = re.split(r" (GREAT BARRIER ISLAND, NORTH SHORE, WHITIANGA & TAURANGA FLIGHTS|ALL OTHER FLIGHTS|EXCESS LUGGAGE) ", policy)
    if (len(parts) != 7 or parts[0] != f"CARRY ON BAGGAGE Every Barrier Air fare includes {carry} kg of permitted Carry-on Baggage."
            or not parts[1].startswith("GREAT") or parts[3] != "ALL OTHER FLIGHTS"
            or not parts[6].startswith("Carriage is subject to space and weight availability")
            or "NZ$" in parts[6] or not int(carry)):
        raise ValueError
    pattern = (r"For each fare paying passenger a luggage allowance of (\d+)kg is permitted \(excluding Seat Only fares\)\. "
               r"Excess luggage may be carried at a discretionary extra charge, applied to luggage "
               r"(\d+)kg and over at a rate of " + PRICE + r" per kg, space available\.?")
    rows = []
    for i, group in enumerate(GROUPS):
        match = re.fullmatch(pattern, parts[2+i*2])
        if (not match or match[1] != weights[i] or match[2] != weights[i] or not int(weights[i])
                or any(pair[i] != weights[i] for pair in fare_weights)):
            skipped.append(dict(name=", ".join(group), reason="Inconsistent allowance or excess rate"))
            continue
        rows.append(dict(flights=list(group), price_group=parts[1+i*2], carry_on_kg=int(carry),
                         premium_economy_checked_kg=int(weights[i]), seat_only=seat,
                         discretionary_excess_nzd_per_kg=match[3], published_threshold=match[2] + "kg and over",
                         free_infants=infant))
    return rows


def equipment_row(item, segment):
    heading, listing = only(r"^<p><strong>([^<]+)</strong>:?</p>\s*<ul>(.*?)</ul>$", segment.strip())
    lines = [text(line) for line in re.findall(r"<li>(.*?)</li>", listing, re.S)]
    if (len(lines) != listing.count("<li") or not lines or not all(lines) or "no guarantee" not in lines[0]
            or text(listing) != " ".join(lines)):
        raise ValueError
    if item == "fishing rod":
        if (heading != "FISHING RODS" or len(lines) != 3 or "$" in text(listing)
                or not re.fullmatch(r"Maximum fishing rod length of [1-9]\d*(?:\.\d+)? metres applies;?", lines[1])
                or lines[2] != "Please remove fish hooks"):
            raise ValueError
        return dict(item=item, one_way_nzd_per_item=None, heading=heading, terms=lines)
    if (len(lines) != (7 if item == "bike" else 6) or "allowance" not in lines[-4]
            or lines[-2] != "no changes on day" or "non refundable" not in lines[-1]
            or "credit" not in lines[-1] or "travel completed" not in lines[-1]):
        raise ValueError
    if item == "bike":
        if not (heading.startswith("BIKES - please call") and "in advance" in heading
                and "No e-bikes or bike boxes" in lines[1] and "both wheels removed" in lines[2]):
            raise ValueError
        unit = "bike"
    else:
        if heading != "SURFBOARDS:" or "Maximum surfboard length" not in lines[1]:
            raise ValueError
        unit = r"SURFBOARD \(fins removed before travel\)"
    amount = re.fullmatch(PRICE + " one way, per " + unit, lines[-3])
    if not amount:
        raise ValueError
    return dict(item=item, one_way_nzd_per_item=amount[1], heading=text(heading), terms=lines)


def equipment(markup, skipped):
    block = only(r"<h5>9\. FREIGHT/LARGE ITEMS/ANIMALS</h5>(.*?)<h5>10\. INFANTS / CHILDREN</h5>", markup)
    segment = block.partition("<p><strong>ANIMALS")[0]
    headings = {"SURFBOARDS": "surfboard", "BIKES": "bike", "FISHING RODS": "fishing rod"}
    # Associate each list with its own heading even if another section disappears.
    markers = list(re.finditer(r"<p><strong>(SURFBOARDS|BIKES|FISHING RODS)\b", segment))
    chunks = {key: [] for key in headings}
    for i, marker in enumerate(markers):
        end = markers[i + 1].start() if i + 1 < len(markers) else len(segment)
        chunks[marker[1]].append(segment[marker.start():end])
    rows = []
    for key, item in headings.items():
        try:
            chunk, = chunks[key]
            rows.append(equipment_row(item, chunk))
        except ValueError:
            skipped.append(dict(name=item, reason="Incomplete or inconsistent equipment terms"))
    return rows


def parse(markup, kind, query=""):
    markup = re.sub(r"<!--.*?-->|<(style|script|svg|template)\b.*?</\1>", "", markup, flags=re.I | re.S)
    if "</html>" not in markup or "\ufffd" in markup or re.search(r"""rel=['"]next""", markup, re.I):
        raise ValueError
    markup = re.sub(r"<(del|s|strike)\b[^>]*>.*?</\1>", "", markup, flags=re.S | re.I)
    page = text(markup)
    month = only(r"Updated: ([A-Za-z]+ \d{4})\b", page)
    date = datetime.strptime(month, "%B %Y")
    now = datetime.now(NZ)
    if (date.year, date.month) > (now.year, now.month):
        raise ValueError
    notes = ["Published terms updated " + month + ". No confirmation of current fees or acceptance.",
             "Carriage is subject to space and weight availability."]
    skipped = []
    if kind == "bags":
        records = luggage(page, skipped)
        notes.append("The allowance and the excess threshold overlap at the boundary. Actual charge unknown. "
                     "Seat Only uses a separate excess rule. Only named flights are shown.")
    else:
        records = equipment(markup, skipped)
        if query in (None, "", "fishing rod") and any(r["item"] == "fishing rod" for r in records):
            notes.append("No fishing rod price stated in section 9. Charge unknown.")
    if skipped:
        notes.append(f"Skipped {len(skipped)} incomplete entries: " + ", ".join(r["name"] for r in skipped))
    rows = [r for r in records if not query or query in [plain(k) for k in r.get("flights", [r.get("item")])]]
    if not rows:
        if skipped:
            raise ValueError
        raise InputError("Unknown flight group or equipment item. See --help.")
    return rows, dict(latest_data=date.strftime("%Y-%m"), timezone="Pacific/Auckland (month only)",
                      currency="NZD", total=len(rows), listed=len(records) + len(skipped), paging_complete=True,
                      partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, warnings=notes)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=("bags", "equipment"))
    parser.add_argument("query", nargs="?", type=plain, help="Flight label or item (exact)")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Barrier Air", licence="© Barrier Air. No open licence found.")
    try:
        args = parser.parse_args(argv)
        if args.kind == "bags":
            choices = [plain(p) for group in GROUPS for p in group]
        else:
            choices = ["bike", "surfboard", "fishing rod"]
            if args.query in ("bikes", "surfboards", "fishing rods"):
                args.query = args.query[:-1]
        if args.query is not None and args.query not in choices:
            raise InputError("Choose " + ", ".join(choices))
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.barrierair.co.nz"}, timeout=16,
                                             max_bytes=500_000, expect_json=False)
        if final.removesuffix("/") != URL.removesuffix("/"):
            raise ValueError
        markup = body.decode("utf-8")
        rows, details = parse(markup, args.kind, args.query)
        return result_envelope(rows, dict(meta, **details))
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.Blocked as exc:
        return error_envelope(4, "Access refused or rate limited.", meta, retry_after=exc.retry_after)
    except (nzfetch.UnexpectedReply, ValueError, IndexError):
        return error_envelope(6, "Incomplete or inconsistent Barrier Air terms. Check the source.", meta)
    except nzfetch.FetchError:
        return error_envelope(5, "Barrier Air unavailable. Try later.", meta)


def main(argv):
    data = lookup(argv)
    error = data.get("error")
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("Barrier Air", meta["total"], "of", meta["listed"], "groups, NZD")
        for r in data["results"]:
            fields = []
            for key, value in r.items():
                if isinstance(value, list):
                    value = ", ".join(value)
                fields.append(f"{key}: {value if value is not None else 'unknown'}")
            print(" | ".join(fields))
        print(*meta["warnings"], sep="\n")
        print(URL, "retrieved", meta["retrieved_at"])
    return error["code"] if error else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
