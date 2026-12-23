#!/usr/bin/env python3
"""Look up New Zealand MusicWorks branches and their published opening hours."""
import argparse
from datetime import date, datetime
from zoneinfo import ZoneInfo
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

URL = "https://www.musicworks.co.nz/store-locations"
RIGHTS = "© MusicWorks Ltd or licensors. Single copy for private, non-commercial use."
ZONE = "Pacific/Auckland"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def normal(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c))


def required(item, field):
    if not isinstance(item, dict):
        raise ValueError("invalid branch record")
    value = item.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError("missing " + field)
    return value.strip()


def specials(data, today):
    if data == []:
        return []
    if not isinstance(data, dict):
        raise ValueError("changed special hours")
    rows = []
    for day, event in sorted(data.items()):
        if date.fromisoformat(day).isoformat() != day:
            raise ValueError("changed special date")
        if day < today:
            continue
        label = required(event, "label")
        if "open" not in event or "close" not in event:
            raise ValueError("missing special times")
        if event["open"] is None and event["close"] is None and "closed" in label.lower():
            rows.append(dict(date=day, label=label, open=None, close=None))
        else:
            rows.append(dict(date=day, label=label, open=required(event, "open"), close=required(event, "close")))
    return rows


def parse(page, today):
    if "Client Challenge" in page:
        raise nzfetch.Blocked("MusicWorks challenge page. Try a home connection.")
    marker = "window.stores = "
    if page.count(marker) != 1 or "</html>" not in page:
        raise ValueError("missing or truncated branch directory")
    payload = page.split(marker)[1]
    stores, end = json.JSONDecoder().raw_decode(payload)
    if not isinstance(stores, list) or not stores or not payload[end:].startswith(";"):
        raise ValueError("empty or incomplete branch list")
    rows = []
    for store in stores:
        label = required(store, "label")
        slug = required(store, "url")
        if store.get("visible") != 1 or not re.fullmatch(r"[a-z0-9-]+", slug):
            raise ValueError("unexpected visibility or branch link")
        address = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", required(store, "address"))).split())
        hours = store.get("openhours")
        if not address or not isinstance(hours, list) or len(hours) != 7:
            raise ValueError("incomplete address or weekly hours")
        for day, line in zip(DAYS, hours):
            if not isinstance(line, str) or not line.strip().startswith(day + " "):
                raise ValueError("missing weekday or hours")
        updated = required(store, "lastupdated")
        stamp = datetime.strptime(updated, "%Y-%m-%d %H:%M:%S").date()
        if stamp.isoformat() > today:
            raise ValueError("future branch update")
        rows.append(dict(name=label, address=address, region=required(store, "region"),
                         url=URL + "/" + slug, weekly_hours=hours, last_updated=updated,
                         special_hours=specials(store.get("specialhours"), today)))
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("duplicate branch")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("place", nargs="?", help="part of branch name, address or region")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, "MusicWorks Ltd", licence=RIGHTS)

    try:
        args = parser.parse_args(argv)
        term = normal(args.place.strip()) if args.place is not None else ""
        if args.place is not None and not term:
            raise InputError("enter a branch name, address or region")
        page = nzfetch.fetch_text(URL, allowed_hosts=["www.musicworks.co.nz"], timeout=12, max_bytes=2_000_000)
        today = datetime.now(ZoneInfo(ZONE)).date().isoformat()
        rows = parse(page, today)
        matches = [r for r in rows if any(term in normal(r[k]) for k in ("name", "address", "region"))]
        if not matches:
            raise InputError("No matching MusicWorks listing. Try a region or omit the filter.")
        info = dict(meta(), total=len(rows), returned=len(matches), paging_complete=True,
                    time_zone=ZONE, special_hours_from=today, last_updated_zone=None,
                    note="Directory hours may be stale. Missing holiday dates mean unknown. No live open status.")
        return result_envelope(matches, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify MusicWorks directory ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(RIGHTS)
        print(f"{info['returned']} of {info['total']} stores. {info['note']}")
        print(f"Hours in {ZONE}, exceptions from {info['special_hours_from']}")
        for row in data["results"]:
            print(row["name"], "•", row["address"], "•", row["region"])
            print("  Updated", row["last_updated"], "(zone unspecified)", row["url"])
            print("  " + " | ".join(row["weekly_hours"]))
            for event in row["special_hours"]:
                times = f"{event['open']} - {event['close']}" if event["open"] else ""
                print(" ", event["date"], event["label"], times)
            if not row["special_hours"]:
                print("  No current or upcoming exceptions listed")
        print(f"{URL} retrieved {info['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
