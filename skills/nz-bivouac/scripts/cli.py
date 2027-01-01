#!/usr/bin/env python3
"""Read Bivouac Outdoor NZ hire prices or store contacts and hours."""
import argparse
from collections import Counter
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
from nztime import NZ
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.bivouac.co.nz"
BASE = "https://" + HOST + "/pages/"
PAGES = {"hire": "gear-hire", "store": "store-locator"}
TZ = "Pacific/Auckland"
WEEK = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
NEXT_PAGE = re.compile(r"""rel\s*=\s*['"]?next\b""", re.I)
WITHDRAWN = re.compile(r"<(?:s|strike|del|script|style|template)\b|<[^>]*(?:line-through|hidden|display\s*:\s*none)", re.I)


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


def match_key(text):
    text = plain(text).replace("&", " and ")
    return " ".join(re.sub(r"[,()]", " ", text).split())


def verified(entries, skipped, kind, parse):
    """Keep ambiguous duplicate names out of both prices and store hours."""
    counts = Counter(plain(name) for name, _ in entries)
    rows = []
    for index, (name, entry) in enumerate(entries, 1):
        try:
            if not plain(name) or counts[plain(name)] > 1 or "\ufffd" in name:
                raise ValueError("missing or duplicate name")
            rows.append(parse(name, entry))
        except (ValueError, KeyError, TypeError, AttributeError):
            skipped.append(f"{kind} {index} {name or 'unnamed'}")
    if not rows:
        raise ValueError(f"No verified {kind} entries. Skipped {len(skipped)}: {', '.join(skipped)}")
    return rows


def hire_row(name, row):
    if WITHDRAWN.search(row) or row.count("<td") != 3:
        raise ValueError("unverified rental row")
    _, price, deposit = [clean(v) for v in re.findall(r"<td>(.*?)</td>", row, re.S)]
    if (clean(row) != f"{name} {price} {deposit}"
            or not all(re.fullmatch(r"\$[0-9]+(?:\.[0-9]{2})?", p) for p in (price, deposit))):
        raise ValueError("unverified rental amounts")
    return dict(name=name, one_day_nzd=price[1:], deposit_nzd=deposit[1:])


def hire(page, skipped=None):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if 'Shopify.currency = {"active":"NZD"' not in page:
        raise ValueError("unverified currency")
    # Scripts contain literal template tags. Remove whole blocks together
    # and keep a marker so an affected row still fails verification.
    page = re.sub(r"<(script|style|template)\b[^>]*>.*?</\1>", "<span hidden></span>", page, flags=re.S | re.I)
    if NEXT_PAGE.search(page):
        raise ValueError("unexpected hire pagination")
    table, = re.findall(r"<table\b[^>]*>.*?</table>", page, re.S)
    if "Terms and Conditions for Gear Hire" not in page:
        raise ValueError("unverified hire page")
    row_pattern = re.compile(r"<tr\b[^>]*>.*?</tr>", re.S)
    raw = row_pattern.findall(table)
    outside = row_pattern.sub("", table)
    if (len(raw) < 2 or len(raw) != table.count("<tr") or WITHDRAWN.search(outside) or clean(outside)
            or re.search(r"</?t[rdh]\b", outside)):
        raise ValueError("missing hire rows")
    if (WITHDRAWN.search(raw[0]) or raw[0].count("<td") != 3
            or [clean(v) for v in re.findall(r"<td>(.*?)</td>", raw[0], re.S)] != ["TYPE OF GEAR", "ONE DAY", "DEPOSIT"]):
        raise ValueError("changed rental table")
    entries = []
    for row in raw[1:]:
        first = re.search(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        entries.append((clean(first[1]) if first else "", row))
    return verified(entries, skipped if skipped is not None else [], "hire row", hire_row)


def hours(item):
    start, end = item["opens"], item["closes"]
    if start == end == "" and item.get("note", "").startswith("Closed "):
        return "Closed"
    if not all(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", t) for t in (start, end)) or start >= end:
        raise ValueError("unrecognised hours")
    return f"{start}-{end}"


def same_locality(short, listed):
    # The card may insert a city between the suburb and region or postcode.
    if short == listed:
        return True
    suburb, comma, rest = short.partition(", ")
    if not comma:
        suburb, _, rest = short.rpartition(" ")
    return bool(suburb and rest and re.fullmatch(
        re.escape(suburb) + r", [^,]+,? " + re.escape(rest), listed))


def store_row(name, item, today, cards):
    phone = item["phone"].strip()
    address = [item["address_line1"].strip(), item["address_line2"].strip()]
    collect = item["click_and_collect_available"]
    if not phone or not all(address) or type(collect) is not bool:
        raise ValueError("missing store details")
    weekly = item["openingHoursSpecification"]
    if not isinstance(weekly, list) or [entry["dayOfWeek"] for entry in weekly] != WEEK:
        raise ValueError("unrecognised weekly schedule")
    exceptions = []
    special = item["specialOpeningHoursSpecification"]
    if not isinstance(special, list):
        raise ValueError("unrecognised dated schedule")
    for entry in special:
        start, end = (date.fromisoformat(entry[key]) for key in ("validFrom", "validThrough"))
        if start > end or not isinstance(entry["note"], str):
            raise ValueError("invalid date range")
        if end >= today:
            exceptions.append(dict(start=str(start), end=str(end), hours=hours(entry), note=entry["note"]))
    listed_address, listed_phone = cards[plain(name)]
    street = address[0] + ", "
    if (not listed_address.startswith(street) or listed_phone != phone or "\ufffd" in listed_address
            or not same_locality(address[1], listed_address[len(street):])):
        raise ValueError("inconsistent store contact details")
    return dict(name=name, address=", ".join(address), listed_address=listed_address,
                phone=phone, click_and_collect=collect,
                weekly={v["dayOfWeek"]: hours(v) for v in weekly}, exceptions=exceptions)


def stores(page, today, skipped=None):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    raw, = re.findall(r'<script id="store-locator-data" type="application/json">(.*?)</script>', page, re.S)
    items = json.loads(raw)["stores"]
    sections = page.split('class="store-card-address ')[1:]
    if (not isinstance(items, list) or not items or not sections
            or NEXT_PAGE.search(page)):
        raise ValueError("missing stores or unexpected pagination")
    # HTML includes the city omitted from address_line2. Card and JSON order differ.
    cards = {}
    card_names = []
    for section in sections:
        fields = re.findall(r"<(?:h2|span)\b[^>]*>(.*?)</(?:h2|span)>", section.split("</div>", 1)[0], re.S)
        if len(fields) >= 3:
            name, address, phone = map(clean, fields[:3])
            card_names.append(name)
            key = plain(name)
            cards[key] = (address, phone.removeprefix("Phone:").strip()) if key not in cards else ("", "")
    if skipped is None:
        skipped = []
    entries = []
    for item in items:
        name = item.get("name") if isinstance(item, dict) else None
        entries.append((name.strip() if isinstance(name, str) else "", item))
    if len(sections) > len(items):
        names = {plain(name) for name, _ in entries}
        missing = [name for name in card_names if plain(name) not in names]
        for index in range(len(sections) - len(items)):
            skipped.append("missing store data " + (missing[index] if index < len(missing) else str(index + 1)))
    return verified(entries, skipped, "store",
                    lambda name, item: store_row(name, item, today, cards))


def fetch_reply(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=2_000_000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or actual.query):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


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
        query = match_key(args.text)
        if args.text is not None and not query:
            raise InputError("Provide a non-empty search or omit it")
        page = fetch_reply(url)
        if "</html>" not in page:
            raise ValueError("incomplete page")
        info = meta()
        skipped = []
        if args.command == "hire":
            rows = hire(page, skipped)
            note = "NZD one-day hire and separate deposit. Equipment varies by branch. Availability unknown."
        else:
            today = datetime.now(NZ).date()
            rows = stores(page, today, skipped)
            info.update(timezone=TZ, exceptions_from=str(today))
            note = ("Pacific/Auckland weekly hours with listed exceptions from " + str(today) +
                    ". Holiday coverage may be incomplete. Click and Collect does not indicate hire availability.")
        matches = [r for r in rows if query in match_key(r["name"] + " " + r.get("address", ""))
                   or query in match_key(r.get("listed_address"))]
        if not matches:
            if skipped:
                raise ValueError(f"Incomplete listing. Skipped {len(skipped)}: {', '.join(skipped)}")
            raise InputError("No matching " + args.command + " entries")
        info.update(total=len(rows) + len(skipped), returned=len(matches), paging_complete=True, updated_at=None,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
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
        if info["partial"]:
            print("Partial. Skipped", info["skipped_count"], *info["skipped"])
        for r in data["results"]:
            if "weekly" not in r:
                print(r["name"], "• one day NZD", r["one_day_nzd"], "• deposit NZD", r["deposit_nzd"])
                continue
            print(r["name"], r["listed_address"], r["phone"], "• Click and Collect", r["click_and_collect"])
            print("  Weekly", ", ".join(d + " " + time for d, time in r["weekly"].items()))
            print("  Listed exceptions", len(r["exceptions"]))
            for v in r["exceptions"]:
                print(" ", v["start"], "to", v["end"], v["hours"], v["note"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
