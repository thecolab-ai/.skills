#!/usr/bin/env python3
"""Read Island Trader freight sailing dates and Port Macquarie cargo windows."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from datetime import date, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.islandtrader.com.au"
URL = "https://" + HOST + "/schedule/"
OWNER = "Birdon Island Trader"
DELIVERY = "https://" + HOST + "/deliveries-to-island-trader/"
PORT = "Australia/Sydney"
ISLAND = "Australia/Lord_Howe"
COLUMNS = ["Voyage", "ETD Port Macquarie", "ETA Lord Howe Island", "Return from Lord Howe Island"]
DAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")


def read_page(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if final.partition("#")[0].rstrip("/") != url.rstrip("/"):
        raise ValueError("Unexpected source redirect")
    return body.decode("utf-8")


def age_warning(days):
    return " The page revision is over 366 days old. Check for updates." if days > 366 else ""


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    # Keep superscripts and other compatibility characters out of voyage numbers.
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def day(value):
    match = re.fullmatch(r"(MON|TUES?|WED|THU(?:RS)?|FRI|SAT|SUN):\s*(\d{1,2})\s*-\s*(\d{1,2})\s*-\s*(\d{4})", value)
    if not match:
        raise ValueError("Unexpected voyage date")
    result = date(int(match[4]), int(match[3]), int(match[2]))
    if match[1][:3] != DAYS[result.weekday()]:
        raise ValueError(f"Weekday mismatch for {value}")
    return result


def sailings(page, today):
    warning, = [clean(x) for x in re.findall(r"<h4\b[^>]*>(.*?)</h4>", page, re.S)
                if "schedule may be subject to change" in x]
    table, = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    headers = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    if headers != COLUMNS or re.search(r"<(?:s|strike|del|td)\b|line-through", table.replace(body, "", 1), re.I):
        raise ValueError("Unexpected route or columns")
    rows, skipped = [], []
    previous = None
    # The publisher omits the last </tr> and has empty spacer rows at the start.
    for position, block in enumerate(re.split(r"(?=<tr\b)", body)):
        if not clean(block) and "<td" not in block:
            continue
        if not position or block.partition("</tr>")[2].strip():
            raise ValueError("Missing voyage row")
        cells = re.findall(r'<td\b[^>]*data-title="([^"]*)"[^>]*>(.*?)</td>', block, re.S)
        voyage = next((clean(v) for k, v in cells if clean(k) == "Voyage"), "")
        index = len(rows) + len(skipped) + 1
        if not re.fullmatch(r"B[0-9]+", voyage):
            skipped.append(f"row {index}")
            if previous is not None:
                previous += 1
            continue
        # Unreadable records still occupy a slot in the published sequence.
        if previous is not None and int(voyage[1:]) != previous + 1:
            raise ValueError("Repeated, missing or unordered voyages")
        previous = int(voyage[1:])
        if (block.count("<td") != 4 or [clean(k) for k, _ in cells] != COLUMNS
                or re.search(r"<(?:s|strike|del)\b|line-through", block, re.I)):
            skipped.append(voyage)
            continue
        try:
            etd, eta, returning = (day(clean(v)) for _, v in cells[1:])
        except ValueError:
            skipped.append(voyage)
            continue
        if not etd <= eta <= returning:
            skipped.append(voyage)
            continue
        if rows and etd.isoformat() <= rows[-1]["etd_port_macquarie"]:
            raise ValueError("Unordered voyage dates")
        rows.append(dict(voyage=voyage, etd_port_macquarie=etd.isoformat(), eta_lord_howe=eta.isoformat(),
                         return_from_lord_howe=returning.isoformat(), etd_date_passed=etd < today))
    if not rows:
        raise ValueError("Missing or incomplete sailing schedule")
    if not skipped and all(date.fromisoformat(r["return_from_lord_howe"]) < today for r in rows):
        warning += " All listed voyages have passed. Future sailings unknown."
    warning += " Estimated local dates only. Service changes, times and actual departures unknown."
    return rows, warning, skipped


def cutoffs(page):
    blocks = re.findall(r"<p\b[^>]*>.*?</p>", page, re.S)
    blocks = [block for block in blocks if not re.search(r"<(?:s|strike|del)\b|line-through", block, re.I)]
    paragraphs = [clean(x) for x in blocks]
    storage, = [s for s in paragraphs if "Cooler/Freezer/Hazardous waste" in s]
    goods, = [s for s in paragraphs if s.startswith("Delivery of goods should occur ")]
    if ("week of departure" not in goods or "To arrange delivery outside" not in goods
            or len(re.findall(r"\d\s*(?:am|pm)\b", goods)) < 2):
        raise ValueError("Incomplete goods delivery conditions")
    pos, = [i for i, s in enumerate(paragraphs) if s.startswith("Contact Hours ")]
    contact, delivery, scope, cargo = paragraphs[pos:pos + 4]
    if (not delivery.startswith("Delivery Hours ") or scope != "On Ship Departure weeks"
            or not cargo.startswith("Cut off for Cargo General Cargo Cut off:") or "Freezer Cargo:" not in cargo
            or any(not re.search(r"\d\s*(am|pm)\b", s) for s in (contact, delivery, storage, *cargo.split("Freezer Cargo:")))):
        raise ValueError("Incomplete delivery or cargo times")
    row = dict(scope=scope, contact_hours=contact, delivery_hours=delivery, goods_delivery_note=goods,
               cargo_cutoffs=cargo, storage_note=storage)
    # The site map paragraph also publishes vehicle limits for this delivery point.
    for paragraph, text in zip(blocks, paragraphs):
        if "site map and Check Points" not in text:
            continue
        link = re.search(r'href="(https://www\.islandtrader\.com\.au/wp-content/uploads/[^"]+)"', paragraph)
        if link:
            row["site_map_url"] = html.unescape(link[1])
        limits = re.search(r"The speed limit .*?maximum height clearance .*?metres\.", text)
        if limits:
            row["site_limits"] = limits[0].replace(" ’s", "’s")
    return [row], ("The goods delivery window differs from general delivery hours. Freezer acceptance and "
                   "cargo cutoff wording may conflict. Preserve all windows. Exceptions unknown.")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=("sailings", "cutoffs"))
    parser.add_argument("--voyage", help="sailing ID, e.g. B216")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.command == "cutoffs":
            url = DELIVERY
            if args.voyage is not None:
                raise Invalid("Cutoffs are general. Use --voyage only with sailings.")
        page = read_page(url, allowed_hosts={HOST}, timeout=15, max_bytes=750000)
        page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
        if (f'property="og:url" content="{url}"' not in page or "</html>" not in page
                or "\ufffd" in page or re.search(r"""rel=['"]next""", page)):
            raise ValueError("Wrong, incomplete or paged source")
        stamp, = re.findall(r'property="article:modified_time" content="([^"]+)"', page)
        modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if not modified.tzinfo or modified > datetime.now(timezone.utc):
            raise ValueError("Old, undated or future page revision")
        skipped = []
        if args.command == "cutoffs":
            rows, note = cutoffs(page)
        else:
            rows, note, skipped = sailings(page, datetime.now(ZoneInfo(PORT)).date())
        voyage = plain(args.voyage).replace(" ", "").upper()
        selected = [r for r in rows if args.voyage is None or r["voyage"] == voyage]
        if not selected and not skipped:
            raise Invalid("Unknown voyage. Omit --voyage for the published schedule.")
        meta = provenance(url, OWNER, latest_data=stamp, licence="© Birdon. No open licence identified.")
        meta.update(port_timezone=PORT, island_timezone=ISLAND, listed=len(rows) + len(skipped), returned=len(selected),
                    paging_complete=True, warning=note + age_warning((datetime.now(timezone.utc) - modified).days))
        if skipped:
            meta.update(skipped_count=len(skipped), skipped=skipped, paging_complete=False)
            warning = f"Skipped {len(skipped)} unverifiable voyages: " + ", ".join(skipped)
            meta["warning"] += " " + warning
            if not selected:
                return error_envelope(6, "Schedule incomplete. " + warning, meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        return error_envelope(6, f"Cannot verify source data: {exc}", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print("Page modified", m["latest_data"], m["returned"], "of", m["listed"])
        print("Port Macquarie", PORT, "| Lord Howe Island", ISLAND)
        print(m["warning"])
        for r in data["results"]:
            if "voyage" in r:
                print(r["voyage"], "ETD Port Macquarie", r["etd_port_macquarie"], "ETA Lord Howe",
                      r["eta_lord_howe"], "return from island", r["return_from_lord_howe"],
                      "(ETD date passed)" if r["etd_date_passed"] else "")
            else:
                print(*r.values(), sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
