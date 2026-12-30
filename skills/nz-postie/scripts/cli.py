#!/usr/bin/env python3
"""Read Postie NZ hours by store, suburb, town or street address."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.postie.co.nz"
BASE = "https://" + HOST + "/stores/all"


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


def normal(text):
    return "".join(c for c in plain(text) if c.isalnum())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
CARD_ID = re.compile(r'class="storeHr j-storehour" data-id="([0-9]+)"')


def field(value):
    if value is not None and (not isinstance(value, str) or "\ufffd" in value):
        raise ValueError("unexpected store field")
    return clean(value or "") or None


def unique(pairs):
    obj = dict(pairs)
    # A duplicate key is invalid even inside a nullable field such as hours.
    return obj if len(obj) == len(pairs) else tuple(pairs)


def store_row(block, key, label, store):
    if (not isinstance(store, dict) or store["visible"] != 1 or str(store["storeid"]) != key
            or not normal(label) or field(store["name"]) != label):
        raise ValueError("unverified store card")
    address = field(store["address"])
    visible = block.split("</p>", 1)[1].split("<span", 1)[0]
    if not address or address != field(visible):
        raise ValueError("unverified address")
    hours = {day: field(store[day]) for day in DAYS}
    special = store["holidayhours"]
    if special is not None and not isinstance(special, str):
        raise ValueError("unexpected holiday hours")
    lines = [text for part in re.split(r"<br\s*/?>|\n", special or "", flags=re.I) if (text := field(part))]
    phone = re.search(r'<a href="tel:[^"]*">([^<]+)</a>', block)
    link = re.search(r'<a href="(https://www\.postie\.co\.nz/store-detail/[a-z0-9-]+/[a-z0-9-]+)">'
                     r'\s*<p class="storeLoc">', block)
    return dict(branch=label, suburb=field(store["suburb"]), city=field(store["city"]),
                address_or_notice=address, weekly_hours=hours, holiday_hours=lines or None,
                phone=field(phone[1]) if phone else None, store_url=link[1] if link else None)


def parse(page, skipped=None):
    if "Client Challenge" in page or "Just a moment..." in page:
        raise nzfetch.Blocked("Postie refused this connection. Try a home connection.")
    prefix = "window.ga_stores = "
    marker = '<div class="storeItem">'
    cards = page.split(marker)[1:]
    relations = re.findall(r"""\srel\s*=\s*("[^"]*"|'[^']*'|[^\s"'/>]+)""", page, re.I)
    if (page.count(prefix) != 1 or "</html>" not in page
            or any("next" in rel.strip("\"'").lower().split() for rel in relations)
            or page.count("j-storehour") > len(cards)):
        raise ValueError("incomplete or paged directory")
    raw = page.split(prefix)[1]
    records, _ = json.JSONDecoder(object_pairs_hook=unique).raw_decode(raw)
    if not cards or not isinstance(records, dict) or len(cards) != len(records):
        raise ValueError("missing or mismatched store cards")
    rows = []
    if skipped is None:
        skipped = []
    keys = Counter(CARD_ID.findall(page))
    for index, card in enumerate(cards, 1):
        block, end, _ = card.partition("<!-- .storeItem -->")
        label = f"card {index}"
        try:
            name, = re.findall(r'<p class="storeLoc">(.*?)</p>', block, re.S)
            label = field(name)
            key, = CARD_ID.findall(block)
            if not label or not end or keys[key] != 1:
                raise ValueError("unverified store ID")
            rows.append(store_row(block, key, label, records[key]))
        except (ValueError, KeyError):
            skipped.append(label or f"card {index}")
    return rows


def matches_store(row, query):
    if any(query in normal(row[k]) for k in ("branch", "suburb", "city")):
        return True
    # Closure notices can mention other stores as alternatives.
    address = row["address_or_notice"]
    notice = re.search(r"\b(closed|closing|closure|(?:last|final) (?:trading day|day of trad(?:e|ing)))\b",
                       address, re.I)
    return not notice and query in normal(address)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("text", nargs="?", help="part of branch, suburb, city or address")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(BASE, "Postie", licence="Copyright Postie. Personal use only.")

    try:
        args = parser.parse_args(argv)
        query = normal(args.text or "")
        if args.text is not None and not query:
            raise InputError("Supply branch, suburb, city or address text")
        raw, _, final = nzfetch.fetch_bytes(BASE, allowed_hosts=[HOST], timeout=15, max_bytes=1_000_000)
        if final.partition("#")[0].removesuffix("/") != BASE.removesuffix("/"):
            raise ValueError("Unexpected store directory redirect")
        page = raw.decode("utf-8", "replace")
        skipped = []
        rows = parse(page, skipped)
        matches = [r for r in rows if matches_store(r, query)]
        info = dict(meta(), total=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                    updated_at=None, timezone="Pacific/Auckland",
                    note="Listings may share an address. Undated local hours (Pacific/Auckland). "
                         "Check closure notices. Missing hours unknown. "
                         "Holiday notes may be past or omit the year. No open-now status.")
        if skipped:
            info.update(skipped_count=len(skipped), skipped=skipped)
            if not matches:
                return error_envelope(6, "Incomplete Postie directory. Cannot verify this lookup.", info)
        if not matches:
            raise InputError("No matching Postie branch, suburb, city or address")
        return result_envelope(matches, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Could not verify Postie directory ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
        return data.get("error", {}).get("code", 0)
    info = data["meta"]
    if info.get("skipped"):
        print("Skipped", info["skipped_count"], "unverified listings –", ", ".join(info["skipped"]), file=sys.stderr)
    if "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(info["returned"], "of", info["total"], "listings •", info["note"])
        for row in data["results"]:
            print(row["branch"], "•", row["address_or_notice"])
            if row["phone"]:
                print("  Listed phone", row["phone"])
            if row["store_url"]:
                print(" ", row["store_url"])
            for day, hours in row["weekly_hours"].items():
                print(" ", day.title(), hours or "unknown")
            print("  Holiday hours")
            for line in row["holiday_hours"] or ["unknown"]:
                print(" ", line)
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
