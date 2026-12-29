#!/usr/bin/env python3
"""Magnetic Island Ferries walk-on price tables in Australian dollars."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope

HOST = "magneticislandferries.com.au"
URL = "https://magneticislandferries.com.au/walk-on-passenger-pricing/"
API = "https://magneticislandferries.com.au/wp-json/wp/v2/pages/4445?_fields=link,modified_gmt,content"
PUBLISHER = "Magnetic Island Ferries"
PRICE = r"\$[0-9]+(?:\.[0-9]{2})?"
CAVEAT = ("AUD. Walk-on passengers only. Resident MultiPass rates require verified island residency. "
          "The page also mentions reduced fares and high season rates. Their application to these "
          "prices is unknown. No effective date or sailing quote.")
TICKETS = ("Adult", "Student", "Child", "Pensioner", "Infant", "Family")
PASSES = ("Adult", "Child", "Student")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def matrix(table, columns, categories):
    header, *body = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if ([text(v) for v in re.findall(r'<th scope="col">(.*?)</th>', header, re.S)] != columns
            or len(body) != len(categories) or table.count("<tr") != 1 + len(body)):
        raise ValueError("changed columns or incomplete fares")
    for category, row in zip(categories, body):
        values = re.findall(r"<td(?: [^>]*)?>(.*?)</td>", row, re.S)
        label, a, b = map(text, values)
        if (row.count("<td") != 3 or not label.split() or label.split()[0] != category
                or len(label) > 90 or "�" in label):
            raise ValueError("changed passenger category")
        yield label, a, b


def pass_price(cell):
    match = re.fullmatch(f"({PRICE}) ({PRICE}) per trip", cell)
    if not match:
        raise ValueError("missing pass price or per-trip amount")
    return {"total": match[1], "per_trip": match[2]}


def parse(page):
    if page["link"] != URL or page["content"]["protected"] is not False:
        raise ValueError("unexpected page or access restriction")
    stamp = datetime.strptime(page["modified_gmt"], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    if stamp > datetime.now(timezone.utc):
        raise ValueError("future fare page")
    source = page["content"]["rendered"]
    body, = re.findall(r'<main class="mif-pricing">(.*?)</main>', source, re.S)
    if (source.count("<table") != 3 or empty_page.next_page(source)
            or "available to verified Magnetic Island residents." not in text(body)
            or "Single walk-on fares are the same for all passengers." not in text(body)
            or "A MultiPass is valid for 10 walk-on trips." not in text(body)):
        raise ValueError("check table coverage and resident terms")
    singles, passes, _ = re.findall(r"<table>.*?</table>", body, re.S)
    for heading, table in (("Walk-On Passenger Fares", singles), ("MultiPass – 10 Walk-On Trips", passes)):
        if not re.search(f"<h2>{heading}</h2>\\s*" + re.escape(table), body):
            raise ValueError("changed table headings")
    rows = []
    for label, one, ret in matrix(singles, ["Ticket Type", "One Way", "Return"], TICKETS):
        if not all(re.fullmatch(PRICE + "|FREE", v) for v in (one, ret)):
            raise ValueError("unknown ticket price")
        rows.append(dict(kind="ticket", passenger=label, one_way=one, return_fare=ret))
    for label, regular, resident in matrix(passes, ["Pass", "Regular", "Island Resident"], PASSES):
        rows.append(dict(kind="multipass", passenger=label, regular=pass_price(regular),
                         island_resident=pass_price(resident)))
    return rows, page["modified_gmt"] + "Z"


def search(args):
    page = empty_page.no_error(nzfetch.fetch_json(API, allowed_hosts={HOST}, timeout=12, max_bytes=150000, same_page=True))
    rows, updated = parse(page)
    matches = [r for r in rows if not args.kind or r["kind"] == args.kind]
    meta = provenance(URL, PUBLISHER, latest_data=updated, licence="Copyright Magnetic Island Ferries")
    meta.update(source_rows=len(rows), returned=len(matches), complete=True, currency="AUD",
                api_url=API, caveat=CAVEAT)
    if (datetime.now(timezone.utc) - datetime.fromisoformat(updated.replace("Z", "+00:00"))).days > 366:
        meta["caveat"] += " Fare page over 366 days old. Confirm prices with the operator."
    return result_envelope(matches, meta)


def display(payload):
    meta = payload["meta"]
    print(PUBLISHER, "|", meta["returned"], "of", meta["source_rows"], "| page modified", meta["latest_data"])
    print(URL, "| retrieved", meta["retrieved_at"])
    print(meta["caveat"])
    for r in payload["results"]:
        if r["kind"] == "ticket":
            print(r["passenger"], "| one way", r["one_way"], "| return", r["return_fare"])
        else:
            a, b = r["regular"], r["island_resident"]
            print(r["passenger"], "| 10 trips", a["total"], a["per_trip"], "per trip | resident",
                  b["total"], b["per_trip"], "per trip")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", nargs="?", choices=("ticket", "multipass"))
    parser.add_argument("--json", action="store_true")
    machine = "--json" in argv
    retry = None
    try:
        payload = search(parser.parse_args(argv))
        if machine:
            print(json.dumps(payload, ensure_ascii=False, allow_nan=False))
        else:
            display(payload)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: {exc}", getattr(exc, "retry_after", None)
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"walk-on fares error: {exc}"
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(URL, PUBLISHER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
