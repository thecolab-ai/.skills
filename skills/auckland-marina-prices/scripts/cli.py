#!/usr/bin/env python3
"""Read Gulf Harbour and Bayswater marina berth rental rate tables."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from collections import Counter
from decimal import Decimal
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch
from source_markup import unstruck_prices, visible_html

SITES = {
    "gulf": ("Gulf Harbour Marina", "https://gulfharbourmarina.co.nz/rates/", ("mono", "multi")),
    "bayswater": ("Bayswater Marina", "https://www.bayswater.co.nz/berths/berth-rental", ("long", "overnight")),
}
PRICE = r"\$[1-9]\d{0,2}(?:,\d{3})*(?:\.\d{2})?"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def marina_key(value):
    name = plain(value).removesuffix(" marina")
    return "gulf" if name == "gulf harbour" else name


def table_key(value):
    name = plain(value).removesuffix(" rates").replace(" ", "")
    return {"monohull": "mono", "multihull": "multi", "longterm": "long"}.get(name, name)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def length_key(table, label, final):
    """Compare equivalent metre labels without changing the displayed units."""
    number = r"(\d+(?:\.\d+)?)"
    if table in ("mono", "multi"):
        length = re.fullmatch(number + r" ?m(\+?) \(" + number + r" ?ft(?: ft)?\)", label)
        if not length or bool(length[2]) != final or Decimal(length[1]) <= 0 or Decimal(length[3]) <= 0:
            raise ValueError
        return Decimal(length[1])
    if table == "long":
        length = re.fullmatch(number + r"( Breakwater| Cat)?", label)
        if not length or Decimal(length[1]) <= 0:
            raise ValueError
        return Decimal(length[1]), length[2]
    band = re.fullmatch(number + "m – " + number + "m", label)
    if not band or not 0 < Decimal(band[1]) < Decimal(band[2]):
        raise ValueError
    return Decimal(band[1]), Decimal(band[2])


def rate_rows(table, lines, skipped):
    """Check individual rates only after verifying table boundaries and headers."""
    candidates = []
    counts = Counter()
    for pos, cells in enumerate(lines, 1):
        label = cells[0] if cells else ""
        try:
            identity = length_key(table, label, pos == len(lines))
            counts[identity] += 1
            if table in ("mono", "multi"):
                label, short, long = cells
                suffix = "/metre/day" if pos == len(lines) else ""
                if not all(re.fullmatch(PRICE + suffix, cell) for cell in (short, long)):
                    raise ValueError
                row = dict(table=table, inclusive_length=label, short_term_daily=short, long_term_daily=long)
            elif table == "long":
                label, feet, daily, thirty = cells
                if (not re.fullmatch(r"\d+(?:\.\d+)?", feet) or Decimal(feet) <= 0
                        or not all(re.fullmatch(PRICE, p) for p in (daily, thirty))):
                    raise ValueError
                row = dict(table=table, meters=label, feet=feet, daily=daily, thirty_days=thirty)
            else:
                label, amount = cells
                if not re.fullmatch(PRICE, amount):
                    raise ValueError
                row = dict(table=table, berth_size=label, overnight=amount)
        except ValueError:
            skipped.append(dict(table=table, position=pos, label=label, reason="Invalid length, price or unit"))
            continue
        candidates.append((pos, label, identity, row))
    rows = []
    previous = 0
    for pos, label, identity, row in candidates:
        if counts[identity] > 1:
            skipped.append(dict(table=table, position=pos, label=label, reason="Duplicate length"))
        else:
            if table in ("mono", "multi"):
                if identity <= previous:
                    raise ValueError("Gulf length bands out of order")
                previous = identity
            rows.append(row)
    if not rows:
        raise ValueError("No verified rates in table")
    return rows


def gulf(page, skipped):
    (intro, section), = re.findall(r"(Inclusive Length means .*?) Marina Berth Rental (.*?) Drystack Rental", text(page))
    (date, conditions), = re.findall(
        r"Rates below are effective (\d+ \w+ \d{4}), and (include GST where applicable\. .*?) Mono-hull", section)
    if ("LOA plus any attachments" not in intro or "up to 14 days" not in conditions
            or "14 or more days" not in conditions or "short-term daily rate" not in conditions
            or "long-term daily rate" not in conditions):
        raise ValueError
    area, = re.findall(r"Marina Berth Rental(.*?)Drystack Rental", page, re.S)
    blocks = re.findall(r"<h3[^>]*>(.*?)</h3>.*?<table>(.*?)</table>", area, re.S)
    if area.count("<table") != 2 or area.count("</table>") != 2:
        raise ValueError
    rows = []
    for (heading, block), table in zip(blocks, ("mono", "multi"), strict=True):
        if text(heading).casefold() != table + "-hull":
            raise ValueError
        lines = re.findall(r"<tr>(.*?)</tr>", block, re.S)
        if (len(lines) != 10 or block.count("<tr") != 10 or "$" in text(lines[0]) or [text(c) for c in re.findall(
                r"<th>(.*?)</th>", lines[0], re.S)] !=
                ["Inclusive Vessel Length", "Short term daily rate", "Long term daily rate"]):
            raise ValueError
        cells = []
        for line in lines[1:]:
            values = [text(c) for c in re.findall(r"<td>(.*?)</td>", line, re.S)]
            if text(line) != " ".join(values):
                values = values[:1]
            cells.append(values)
        rows.extend(rate_rows(table, cells, skipped))
    if "$" in text(re.sub(r"<tr>.*?</tr>", "", area, flags=re.S)):
        raise ValueError
    notes = ["Day 14 appears in both stay bands. Which rate applies is unknown.",
             "Printed feet can be inconsistent, including duplicate or repeated units. No conversion performed.",
             "Rates labelled with a plus sign are per metre per day."]
    return rows, date, [intro, "Prices " + conditions], notes


def rich_table(block, headers, count):
    heading, = re.findall(r"\{start header\}(.*?)\{end header\}", block)
    lines = re.findall(r"\{start row\}(.*?)\{end row\}", block)
    if ("$" in re.sub(r"\{start row\}.*?\{end row\}", "", block)
            or heading != headers or len(lines) != count or block.count("{") != 2 + count * 2
            or block.count("}") != 2 + count * 2):
        raise ValueError
    return [line.split(" | ") for line in lines]


def bayswater(page, skipped):
    content = text(page)
    (day, rest, section, extra), = re.findall(
        r"Berth Rental Rates Effective from the (\d+)(?:st|nd|rd|th) of (\w+ \d{4}) (.*?) "
        r"Additional Information (.*?) Berth Rental Request", content)
    long, overnight, power = re.findall(r"\{start table\}(.*?)\{end table\}", section)
    labels = re.sub(r"\{start table\}.*?\{end table\}", "#", section)
    if labels != "LONG TERM RATES (minimum 7 days) # OVERNIGHT RATES (1 – 7 nights) # POWER CHARGES #":
        raise ValueError
    stays = rich_table(long, "Meters | Feet | Daily Rate (incl GST) | 30 Days", 23)
    nights = rich_table(overnight, "Berth Size | Overnight Rate", 4)
    rows = rate_rows("long", stays, skipped) + rate_rows("overnight", nights, skipped)
    charges = rich_table(power, "Duration | Rate", 2)
    if ([a for a, b in charges] != ["1 – 7 nights", "Ongoing rental"] or not all(b for a, b in charges)
            or not extra.startswith("All prices are including GST") or "prior approval" not in extra
            or "Commercial vessels" not in extra or "bond" not in extra or not extra.endswith("time of booking.")):
        raise ValueError
    conditions = ["Long term minimum 7 days. Overnight 1 – 7 nights."]
    conditions.extend(f"Power {a}: {b}" for a, b in charges)
    conditions.append(" ".join(extra.replace("\uf0a0", " ").split()))
    conditions.extend(re.findall(
        r"(?:Please note that all berth renters need to provide [^.]+|"
        r"You will be required to present an insurance certificate [^.]+|"
        r"You will be required to provide a copy of EWoF [^.]+|"
        r"Berth rental is subject to availability [^.]+)\.", content))
    notes = ["Seven nights and a minimum of seven days can overlap. Applicable rate unknown.",
             "Power date and units are printed as given. Their interpretation is unconfirmed.",
             "Long-term columns refer to a day and 30 days. No monthly amount inferred."]
    return rows, day + " " + rest, conditions, notes


def parse(page, marina, table=None):
    page = visible_html(page, prices=True)
    unstruck_prices(page)
    page = re.sub(r"<(script|style|svg)\b.*?</\1>", "", page, flags=re.I | re.S)
    if "</html>" not in page or "\ufffd" in page or re.search(r"""rel=['"]next""", page, re.I):
        raise ValueError
    skipped = []
    records, date, conditions, notes = (gulf if marina == "gulf" else bayswater)(page, skipped)
    start = datetime.strptime(date, "%d %B %Y").date()
    age = (datetime.now(NZ).date() - start).days
    if age < 0:
        raise ValueError
    if age > 365:
        notes.append("Rates took effect over a year ago and may be stale.")
    notes.append("No confirmation of current prices or berth availability.")
    rows = [r for r in records if table is None or r["table"] == table]
    if not rows:
        raise InputError("Unknown table for this marina.")
    return rows, dict(latest_data=start.isoformat(), timezone="Pacific/Auckland", currency="NZD (assumed)",
                      total=len(rows), listed=len(records) + len(skipped), paging_complete=True,
                      partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                      conditions=conditions, warnings=notes)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("marina", type=marina_key, choices=SITES)
    parser.add_argument("--table", type=table_key, help="gulf: mono, multi. bayswater: long, overnight")
    parser.add_argument("--json", action="store_true")
    owner, url, tables = SITES["gulf"]
    try:
        args = parser.parse_args(argv)
        owner, url, tables = SITES[args.marina]
        if args.table is not None and args.table not in tables:
            raise InputError("Choose " + " or ".join(tables))
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={urlsplit(url).hostname}, timeout=18,
                                             max_bytes=800_000, expect_json=False)
        if final.rstrip("/") != url.rstrip("/"):
            raise ValueError("Redirect changed the rate page")
        page = body.decode("utf-8")
        rows, details = parse(page, args.marina, args.table)
        meta = provenance(url, owner, licence=f"© {owner}. No open licence found.")
        return result_envelope(rows, dict(meta, **details))
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.Blocked as exc:
        return error_envelope(4, "Access refused or rate limited.", provenance(url, owner), retry_after=exc.retry_after)
    except (nzfetch.UnexpectedReply, IndexError, ValueError):
        return error_envelope(6, "Rate schedule changed or incomplete. Check the marina page.", provenance(url, owner))
    except nzfetch.FetchError:
        return error_envelope(5, "Marina unavailable. Try later.", provenance(url, owner))


def main(argv):
    data = lookup(argv)
    error = data.get("error")
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(meta["publisher"], "effective", meta["latest_data"], meta["timezone"], meta["currency"])
        print(meta["total"], "of", meta["listed"], "berth rows")
        if meta["partial"]:
            print("Skipped rates", meta["skipped_count"], meta["skipped"])
        for r in data["results"]:
            print(" | ".join(f"{key}: {value}" for key, value in r.items()))
        print(*meta["conditions"], *meta["warnings"], sep="\n")
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return error["code"] if error else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
