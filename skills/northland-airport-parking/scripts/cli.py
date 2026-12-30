#!/usr/bin/env python3
"""Read the public parking tariff at Kerikeri or Whangārei airport."""
import argparse
import unicodedata
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

KKE = "https://www.bayofislandsairport.co.nz/parking-transfers"
WRE = "https://whangareiairport.co.nz/car-parking"
SOURCES = {"kke": (KKE, "Bay of Islands Airport"), "wre": (WRE, "Whangarei District Airport")}
NAMES = {"kerikeri": "kke", "bay of islands": "kke", "whangarei": "wre", "whangarei district": "wre"}
MONEY = r"\$[0-9]+(?:\.[0-9]{2})?"
NOTE = "NZD assumed. No effective or update date published. Rates may have changed."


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


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", fragment)).replace("\u200b", "").split())


def withdrawn(fragment):
    return re.search(r"<(?:del|strike|s)\b|line-through|display:\s*none|\shidden\b", fragment, re.I)


def details(blocks, tag, required):
    """Keep conditions together. Withhold a damaged section without losing the tariff."""
    if len(blocks) != 1 or withdrawn(blocks[0]):
        return None
    block = blocks[0]
    pattern = rf"<{tag}\b[^>]*>.*?</{tag}>"
    parts = re.findall(pattern, block, re.S)
    lines = [clean(part) for part in parts]
    if (not all(lines) or len(parts) != block.count(f"<{tag}") or len(parts) != block.count(f"</{tag}>")
            or "\ufffd" in block or clean(re.sub(pattern, "", block, flags=re.S))):
        return None
    if all(any(re.search(pattern, line, re.I) for line in lines) for pattern in required):
        return lines
    return None


def kerikeri(page, meta):
    if f'rel="canonical" href="{KKE}"' not in page:
        raise ValueError("Unexpected Kerikeri page")
    # Two sibling blocks of paragraphs. Never discard an empty cell before pairing.
    block, = re.findall(r"Parking Tariff(.*?)Pricing is inclusive of GST", page, re.S)
    columns = re.findall(r"<div\b[^>]*>(?=\s*<p\b).*?</div>", block, re.S)
    remainder = block
    cells = []
    for col in columns:
        remainder = remainder.replace(col, "", 1)
        parts = re.findall(r"<p\b[^>]*>.*?</p>", col, re.S)
        if (len(parts) != col.count("<p") or len(parts) != col.count("</p>")
                or withdrawn(col.split(">", 1)[0]) or clean(re.sub(r"<p\b[^>]*>.*?</p>", "", col, flags=re.S))):
            raise ValueError("Malformed or withdrawn tariff column")
        cells.append(parts)
    if len(cells) != 2 or clean(remainder) or withdrawn(remainder):
        raise ValueError("Unexpected tariff columns")
    labels, prices = cells
    if not labels or len(labels) != len(prices):
        raise ValueError("Cannot align tariff durations and prices")
    hint, = re.findall(r"Enjoy the first (\d+) minutes free of charge", clean(page))
    paragraphs = re.findall(r"<div\b[^>]*>(?=\s*<p\b).*?</div>", page, re.S)
    payment = details([p for p in paragraphs if "ticketless" in clean(p).casefold()], "p",
                      ("registration", "entry", "kiosk", "online", "before exiting"))
    meta.update(gst="inclusive", access=None, payment=payment, lost_ticket=None)
    rows = []
    for left, right in zip(labels, prices):
        label, price = clean(left), clean(right)
        if re.fullmatch(r"0[-–]\d+ minutes", label):
            if label[2:] != hint + " minutes":
                raise ValueError("Conflicting free parking statements")
            if price.casefold() != "free":
                price = ""
        elif re.fullmatch(r"\d+[-–]\d+ minutes|\d+ hours stay", label):
            if not re.fullmatch(MONEY, price):
                price = ""
        elif re.fullmatch(r"Per/hr after \d+ hrs", label):
            if not re.fullmatch(MONEY + r"\s*/h", price):
                price = ""
        elif re.fullmatch(r"Daily Max - (?:\d+-\d+\s*days|day \d+ onwards)", label):
            if not re.fullmatch(MONEY + r"\s*/day", price):
                price = ""
        else:
            price = ""
        rows.append((label, "" if withdrawn(left + right) else price))
    return rows, {
        "Free period": r"0[-–]", "Second interval": r"[1-9]\d*[-–]", "Hourly rate": r"Per/hr",
        "Fixed stay": r"\d+ hours stay", "Initial cap": r"Daily Max - \d", "Later cap": r"Daily Max - day",
    }


def whangarei(page, meta):
    if "Whangarei Airport Car Park Information" not in page:
        raise ValueError("Unexpected Whangārei page")
    # Look for the next heading only after the list. A rate itself may use bold text.
    block, = re.findall(r"<p\b[^<>]*><strong>Parking Rates</strong></p>.*?</ul>"
                        r".*?(?=<p\b[^<>]*><strong>|</html>)", page, re.S)
    if len(re.findall(r"<ul\b", block)) != 1:
        raise ValueError("Ambiguous parking rates list")
    listing, = re.findall(r"<ul\b[^>]*>.*?</ul>", block, re.S)
    if withdrawn(block.split("<ul")[0]) or withdrawn(listing.split(">", 1)[0]):
        raise ValueError("Withdrawn parking rates")
    items = re.findall(r"<li\b[^>]*>.*?</li>", listing, re.S)
    if len(items) != listing.count("<li") or clean(re.sub(r"<li\b[^>]*>.*?</li>", "", listing, flags=re.S)):
        raise ValueError("Unrecognised parking list")

    def section(heading, *required):
        blocks = re.findall(rf"(<p\b[^>]*><strong>{heading}</strong></p>)\s*(<ul\b.*?</ul>)", page, re.S)
        if len(blocks) != 1 or withdrawn(blocks[0][0]):
            return None
        return details([blocks[0][1]], "li", required)

    meta.update(gst=None,
                payment=section("Payment Options", "EFTPOS", "PayWave", "cash", "Exit gate"),
                lost_ticket=section("Lost Ticket Policy", "^Lost ticket fee: " + MONEY + "$",
                                    "refund", "CCTV", "^Processing fee: " + MONEY + "$",
                                    "Include:", r"\d+ business days"),
                access=section("Security &amp; Access", r"Gates locked.*\d", "delayed flights", "airline assistance",
                               "call security", "^" + MONEY + r"\s+.*after-hours release"))
    rates = {
        "First hour": "Free",
        r"After \d+ hours?": MONEY + r" per hour, capped at " + MONEY + r" per 24 hours",
        r"After \d+ days?": MONEY + r" per 24 hours",
        "Maximum charge": MONEY + r" by day \d+, no further charges beyond this",
    }
    rows = []
    for item in items:
        label, _, price = clean(item).partition(": ")
        if withdrawn(item) or not any(re.fullmatch(band, label) and re.fullmatch(pattern, price)
                                      for band, pattern in rates.items()):
            price = ""
        rows.append((label, price))
    return rows, {
        "First hour": "First hour", "Hourly rate": r"After \d+ hour",
        "Daily rate": r"After \d+ day", "Maximum charge": "Maximum charge",
    }


def parse(page, code, meta):
    page = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", page, flags=re.I | re.S)
    if "</html>" not in page.lower() or re.search(
            r"""\srel\s*=\s*(?:"[^"]*\bnext\b|'[^']*\bnext\b|next\b)|load more|pagination""", page, re.I):
        raise ValueError("Incomplete or paged schedule")
    rows, markers = (kerikeri if code == "kke" else whangarei)(page, meta)
    counts = Counter(k for k, _ in rows)
    results, skipped = [], []
    for pos, (label, rate) in enumerate(rows, 1):
        if not rate or counts[label] > 1:
            skipped.append(f"Band {pos}: {label or 'unknown'}")
        else:
            results.append(dict(band=label, rate=rate))
    missing = [m for m, pattern in markers.items() if not any(re.match(pattern, k) for k in counts)]
    if code == "wre" and not meta["access"]:
        missing.append("Security and access conditions")
    if code == "wre" and not meta["lost_ticket"]:
        missing.append("Lost ticket policy")
    if not meta["payment"]:
        missing.append("Payment options")
    if not results:
        raise ValueError("No verifiable rates")
    meta.update(total=len(rows), returned=len(results), skipped_count=len(skipped), skipped=skipped,
                partial=bool(skipped or missing), missing=missing, paging_complete=True,
                latest_data=None, currency="NZD", note=NOTE, timezone="Pacific/Auckland")
    return result_envelope(results, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("airport", nargs="+", help="KKE (Kerikeri, Bay of Islands) or WRE (Whangārei)")
    parser.add_argument("--json", action="store_true")
    url, owner = KKE, "Bay of Islands Airport and Whangarei District Airport"
    try:
        name = plain(" ".join(parser.parse_args(argv).airport)).removesuffix(" airport")
        code = NAMES.get(name, name)
        if code not in SOURCES:
            raise Invalid("Choose KKE (Kerikeri) or WRE (Whangārei)")
        url, owner = SOURCES[code]
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[urlsplit(url).hostname],
                                             timeout=15, max_bytes=1_500_000, expect_json=False)
        if final != url:
            raise ValueError("Redirect changed the requested parking page")
        return parse(body.decode("utf-8"), code, provenance(url, owner))
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify parking tariff: {exc}", provenance(url, owner))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m["publisher"], m["source_url"], "retrieved", m["retrieved_at"])
        print(m["note"], "GST", m["gst"] or "unknown")
        print(m["returned"], "of", m["total"], "bands")
        if m["partial"]:
            print(f"Partial. Skipped {m['skipped_count']} of {m['total']} bands", *m["skipped"], sep=" | ")
            if m["missing"]:
                print("Missing", *m["missing"], sep=" | ")
        for row in data["results"]:
            print(row["band"], row["rate"], sep=" | ")
        if m["payment"]:
            print("Payment", *m["payment"], sep="\n")
        if m["lost_ticket"]:
            print("Lost ticket policy", *m["lost_ticket"], sep="\n")
        if m["access"]:
            print("Access (Pacific/Auckland)", *m["access"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
