#!/usr/bin/env python3
"""Read Bivouac Outdoor NZ hire prices or store contacts and hours."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.bivouac.co.nz"
BASE = "https://" + HOST + "/pages/"
PAGES = {"hire": "gear-hire", "store": "store-locator"}
TZ = "Pacific/Auckland"
WEEK = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def hire(page):
    table, = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if 'Shopify.currency = {"active":"NZD"' not in page or "Terms and Conditions for Gear Hire" not in page:
        raise ValueError("unverified currency or hire page")
    raw = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if len(raw) != table.count("<tr") or len(raw) < 2:
        raise ValueError("missing hire rows")
    cells = [[clean(v) for v in re.findall(r"<td>(.*?)</td>", row, re.S)] for row in raw]
    if cells[0] != ["TYPE OF GEAR", "ONE DAY", "DEPOSIT"] or table.count("<td") != len(raw) * 3:
        raise ValueError("changed rental table")
    rows = []
    for name, price, deposit in cells[1:]:
        if not name or not all(re.fullmatch(r"\$[0-9]+(?:\.[0-9]{2})?", p) for p in (price, deposit)):
            raise ValueError("unverified rental amounts")
        rows.append(dict(name=name, one_day_nzd=price[1:], deposit_nzd=deposit[1:]))
    return rows


def hours(item):
    start, end = item["opens"], item["closes"]
    if start == end == "" and item.get("note", "").startswith("Closed "):
        return "Closed"
    if not all(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", t) for t in (start, end)) or start >= end:
        raise ValueError("unrecognised hours")
    return f"{start}-{end}"


def stores(page, today):
    raw, = re.findall(r'<script id="store-locator-data" type="application/json">(.*?)</script>', page, re.S)
    items = json.loads(raw)["stores"]
    if not items or len(items) != page.count('class="store-card-address ') or 'rel="next"' in page:
        raise ValueError("store card count mismatch")
    rows = []
    for item in items:
        name, phone = item["name"].strip(), item["phone"].strip()
        address = [item["address_line1"].strip(), item["address_line2"].strip()]
        collect = item["click_and_collect_available"]
        if not name or not phone or not all(address) or type(collect) is not bool:
            raise ValueError("missing store details")
        weekly = item["openingHoursSpecification"]
        if [entry["dayOfWeek"] for entry in weekly] != WEEK:
            raise ValueError("unrecognised weekly schedule")
        exceptions = []
        for entry in item["specialOpeningHoursSpecification"]:
            start, end = (date.fromisoformat(entry[key]) for key in ("validFrom", "validThrough"))
            if start > end:
                raise ValueError("invalid date range")
            if end >= today:
                exceptions.append(dict(start=str(start), end=str(end), hours=hours(entry), note=entry["note"]))
        rows.append(dict(name=name, address=", ".join(address), phone=phone, click_and_collect=collect,
                         weekly={v["dayOfWeek"]: hours(v) for v in weekly}, exceptions=exceptions))
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=PAGES)
    parser.add_argument("text", nargs="?")
    parser.add_argument("--json", action="store_true")
    url = BASE + PAGES["hire"]

    def meta():
        return provenance(url, "Bivouac Outdoor", licence="Bivouac Outdoor personal, non-commercial use only.")

    try:
        args = parser.parse_args(argv)
        url = BASE + PAGES[args.command]
        if args.text is not None and not args.text.strip():
            raise InputError("Provide a non-empty search or omit it")
        query = plain(args.text)
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=2_000_000)
        if "</html>" not in page:
            raise ValueError("incomplete page")
        info = meta()
        if args.command == "hire":
            rows = hire(page)
            note = "NZD one-day hire and separate deposit. Equipment varies by branch. Availability unknown."
        else:
            today = datetime.now(ZoneInfo(TZ)).date()
            rows = stores(page, today)
            info.update(timezone=TZ, exceptions_from=str(today))
            note = ("Pacific/Auckland weekly hours with listed exceptions from " + str(today) +
                    ". Holiday coverage may be incomplete. Click and Collect does not indicate hire availability.")
        if len({r["name"] for r in rows}) != len(rows):
            raise ValueError("duplicate names")
        matches = [r for r in rows if query in plain(r["name"] + " " + r.get("address", ""))]
        if not matches:
            raise InputError("No matching " + args.command + " entries")
        info.update(total=len(rows), returned=len(matches), paging_complete=True, updated_at=None,
                    note="Undated. Personal non-commercial use only. " + note)
        return result_envelope(matches, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Bivouac data ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(info["returned"], "of", info["total"], "•", info["note"])
        for r in data["results"]:
            if "weekly" not in r:
                print(r["name"], "• one day NZD", r["one_day_nzd"], "• deposit NZD", r["deposit_nzd"])
                continue
            print(r["name"], r["address"], r["phone"], "• Click and Collect", r["click_and_collect"])
            print("  Weekly", ", ".join(d + " " + time for d, time in r["weekly"].items()))
            print("  Listed exceptions", len(r["exceptions"]))
            for v in r["exceptions"]:
                print(" ", v["start"], "to", v["end"], v["hours"], v["note"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
