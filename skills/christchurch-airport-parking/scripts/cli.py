#!/usr/bin/env python3
"""Read Christchurch Airport drive-up charges by car park and duration."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.christchurchairport.co.nz/travellers/parking-and-transport/parking-options/drive-up-rates/"
OWNER = "Christchurch International Airport Limited"
TERMS = "https://www.christchurchairport.co.nz/terms-and-conditions/"
NOTE = "Drive-up prices only. No effective date published. Extra days include part days."
DAYS = ["1-2 days", "2-3 days", "3-4 days", "Subsequent days (or part thereof)"]
HOURS = ["2-3 hrs", "3-4 hrs", "4 hrs-1 day"] + DAYS
STAY = ["0-60 min", "1-2 hrs"] + HOURS
PARKS = {
    "express": ("Express Park", ["0-15 min", "16-30 min", "31-45 min", "46-60 min", "1-2 hrs"] + HOURS),
    "park-and-ride": ("Park and Ride", ["0-1 day"] + DAYS),
    "short-stay": ("Short Stay", STAY),
    "long-stay": ("Long Stay", STAY),
    "orchard-road": ("Orchard Road car park", ["0-2 hrs"] + HOURS),
}


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not final or final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect to a different resource")
    return body.decode("utf-8")


def text(markup):
    markup = re.sub(r"<br\b[^>]*>", " ", markup, flags=re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", markup)).split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def park_key(value):
    term = plain(value.replace("&", " and "))
    for key, (name, _) in PARKS.items():
        if term in (plain(key), plain(name)):
            return key
    return value


def payment_notes(page):
    guide = page.partition("<h3>Your Guide to Ticketless Parking</h3>")[2]
    notes = re.findall(r"<p><strong>Please note:</strong></p>\s*<p>([^<]*(?:<br\s*/?>[^<]*)*)</p>", guide)
    if len(notes) != 1:
        return []
    lines = [text(line) for line in re.split(r"<br\s*/?>", notes[0])]
    return [line.removeprefix("- ") for line in lines] if all(line.startswith("- ") for line in lines) else []


def parse(page, skipped=None):
    if skipped is None:
        skipped = []
    before, end, _ = page.partition("<h3>Your Guide to Ticketless Parking</h3>")
    if (not end or "</html>" not in page or before.count("<table") != len(PARKS)
            or re.search(r"""rel\s*=\s*(?:['"][^'"<>]*\s|['"]?)next\b""", page, re.I)):
        raise ValueError("Missing or unexpected drive-up tables")
    intro = before.rsplit("</h1>", 1)[-1].split("<h4", 1)[0]
    if "".join(text(intro).split()) != "Thedrive-upratesforourcarparksarelistedbelow.":
        raise ValueError("Check new drive-up conditions or dates")
    if any(text(tail.split("<h4", 1)[0]) for tail in before.split("</table>")[1:]):
        raise ValueError("Check additional rate conditions")
    pairs = re.findall(r"<h4\b[^>]*>((?:(?!</h4>).)*)</h4>\s*(<table\b[^>]*>.*?</table>)", before, re.S)
    if len(pairs) != len(PARKS):
        raise ValueError("Missing car park or incomplete rate table")
    results = []
    hidden = re.compile(r"<(?:del|s|strike)\b|line-through|\bhidden\b|display\s*:\s*none|"
                        r"\b(?:row|col)span\b", re.I)
    for (key, (name, durations)), (heading, table) in zip(PARKS.items(), pairs):
        rows = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
        outside = re.sub(r"<tr\b[^>]*>.*?</tr>", "", table, flags=re.S)
        if (text(heading) != name or len(rows) != len(durations) + 1
                or table.count("<tr") != len(rows) or table.count("</tr>") != len(rows)
                or hidden.search(outside + rows[0]) or text(outside)):
            raise ValueError(f"Changed car park or band count at {name}")
        cells = []
        for row in rows:
            cell = r"<td\b[^>]*>(.*?)</td>"
            outside_cells = re.sub(cell, "", row, flags=re.S)
            if text(outside_cells) or re.search(r"</?t[hd]\b", outside_cells):
                cells.append([])
            else:
                cells.append([text(td) for td in re.findall(cell, row, re.S)])
        if cells[0] != ["Length of stay", "Drive-up rates"]:
            raise ValueError(f"Unexpected rate columns at {name}")
        for duration, row, pair in zip(durations, rows[1:], cells[1:]):
            money = r"\$[1-9]\d*(?:\.\d{2})?"
            extra = duration == DAYS[-1]
            pattern = r"\+" + money + " per day" if extra else money
            if (len(pair) != 2 or pair[0] != duration or not re.fullmatch(pattern, pair[1])
                    or row.count("<td") != 2 or row.count("$") != 1
                    or hidden.search(row)):
                skipped.append(dict(park=key, car_park=name, expected_length_of_stay=duration,
                                    reason="Unverified duration or charge"))
                continue
            results.append(dict(park=key, car_park=name, length_of_stay=pair[0], drive_up_rate=pair[1],
                                additional_per_day_or_part=extra))
    return results


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--park", type=park_key, choices=PARKS)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = fetch_text(URL, timeout=12, max_bytes=2_000_000,
                          allowed_hosts={"www.christchurchairport.co.nz"})
        page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
        skipped = []
        bands = parse(page, skipped)
        selected = [r for r in bands if args.park is None or r["park"] == args.park]
        meta = provenance(URL, OWNER, licence=TERMS)
        meta.update(currency="NZD", time_zone="Pacific/Auckland", page_date=None, note=NOTE,
                    returned=len(selected), total_bands=len(bands) + len(skipped), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    payment_notes=payment_notes(page))
        if not selected:
            return error_envelope(6, "No verifiable rates for the requested parking selection", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify CHC drive-up rates: {exc}", provenance(URL, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"Christchurch Airport | NZD | Pacific/Auckland | {m['returned']}/{m['total_bands']} bands")
        print(NOTE)
        for note in m["payment_notes"]:
            print(note)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], "bands")
            for item in m["skipped"]:
                print(item["car_park"], item["expected_length_of_stay"], item["reason"], sep=" | ")
        for row in data["results"]:
            print(row["car_park"], row["length_of_stay"], row["drive_up_rate"], sep=" | ")
        print(f"© {OWNER} | {URL} | retrieved {m['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
