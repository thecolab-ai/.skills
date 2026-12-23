#!/usr/bin/env python3
"""Read Auckland Transport's central car park casual rates and access conditions."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://at.govt.nz/driving-and-parking/find-parking/parking-in-central-auckland"
WEEK = ("Monday to Friday", "Saturday and Sunday")
DAYS = WEEK + ("Public holidays",)
# Expected number of rates per time band, then the operating and address list lengths.
PARKS = {
    "civic": ("Civic", DAYS, ((5, 1), (5,), (5,)), 4, 2),
    "victoria": ("Victoria Street", DAYS, ((5, 4), (4,), (4,)), 4, 2),
    "fanshawe": ("Fanshawe Street", WEEK, ((5,), (1,)), 3, 2),
    "upper-queen": ("Upper Queen Street", ("Monday to Sunday",), ((2,),), 1, 1),
}
NOTE = ("Casual rates only. Page date and current validity unknown. Rates may change. "
        "Read operating hours, access limits and exceptions with the published prices.")
TERMS = "© Auckland Transport. Personal, non-commercial access. See AT copyright statement."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    text = re.sub(r"<br\s*/?>", " | ", text)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def icon_list(match):
    items = json.loads(html.unescape(match[1]))
    if not isinstance(items, list) or not items:
        raise ValueError("Missing card contents")
    lines = []
    for item in items:
        if not isinstance(item["text"], str) or not item["text"].strip():
            raise ValueError("Missing card text")
        lines.append("<li>" + html.escape(item["text"]) + "</li>")
    return "".join(lines)


def split_once(text, pattern):
    before, after = re.split(pattern, text)
    return before, after


def list_section(section, count):
    items = [clean(v) for v in re.findall(r"<li\b[^>]*>(.*?)</li>", section, re.S)]
    if len(items) != count or not all(items) or section.count("</li>") != count:
        raise ValueError("Changed operating or address list")
    return items, paragraphs(section)


def paragraphs(text):
    matches = re.findall(r"<p\b[^>]*>(.*?)</p>", text, re.S)
    if len(matches) != text.count("</p>") or len(matches) != len(re.findall(r"<p\b", text)):
        raise ValueError("Incomplete price or condition text")
    return [clean(p) for p in matches if clean(p)]


def parse(page, park):
    name, days, expected, hours_count, address_count = PARKS[park]
    title = name + " car park"
    if re.findall(r"<title>(.*?)</title>", page, re.S) != [title] or "</html>" not in page:
        raise ValueError("Wrong or incomplete car park page")
    _, section = split_once(page, r"<h2\b[^>]*>Parking rates</h2>")
    stop = "Car park features" if park == "upper-queen" else "Paying for parking"
    section, _ = split_once(section, rf"<h[25]\b[^>]*>{stop}</h[25]>")
    section = re.sub(r'<at-icon-list\b[^>]*\bitems="([^"]*)"[^>]*>', icon_list, section)
    section = re.sub(r'<at-comparison-card-cell\b[^>]*cell-title="([^"]+)"[^>]*>', r"<h6>\1</h6>", section)
    rates, details = split_once(section, r"<h2\b[^>]*>Hours and location</h2>")
    _, hours = split_once(details, r"<h[35]\b[^>]*>Operating hours</h[35]>")
    hours, address = split_once(hours, r"<h[35]\b[^>]*>Address</h[35]>")
    operating, restrictions = list_section(hours, hours_count)
    location, access = list_section(address, address_count)
    if park == "upper-queen":
        rates = rates.replace("<li>", "<p>").replace("</li>", "</p>")
    chunks = re.split(r"<h[35]\b[^>]*>(.*?)</h[35]>", rates, flags=re.S)
    if tuple(clean(h) for h in chunks[1::2]) != days:
        raise ValueError("Unexpected day groups")
    bands, notes = [], []
    for day, card, counts in zip(days, chunks[2::2], expected, strict=True):
        periods = re.split(r"<h[46]\b[^>]*>(.*?)</h[46]>", card, flags=re.S)
        if park == "upper-queen":
            time, body = split_once(card, r": (?=\$)")
            periods = ["", clean(time), "<p>" + body]
        if len(periods) != 1 + 2 * len(counts):
            raise ValueError("Missing time bands")
        for heading, block, count in zip(periods[1::2], periods[2::2], counts, strict=True):
            hours_label = clean(heading)
            if not re.fullmatch(r"\d{1,2}[ap]m (?:to (?:\d{1,2}[ap]m|midnight)|until close)", hours_label):
                raise ValueError("Changed time label")
            lines = paragraphs(block)
            if not lines:
                raise ValueError("Missing price band")
            money = r"\$[0-9]+(?:\.[0-9]{2})?"
            if count > 2:
                labels = [f"{i} hour" + ("s" if i != 1 else "") for i in range(1, count)]
                labels.append(f"{count} or more hours")
                pattern = r" \| ".join(label + ": " + money for label in labels)
            elif count == 2:
                pattern = money + " per hour for the first 2 hours, then " + money + " per hour"
            elif park == "civic":
                pattern = money + r" flat fee applies\."
            else:
                pattern = "Flat rate of " + money
            if not re.fullmatch(pattern, lines[0]):
                raise ValueError("Incomplete rate or changed price thresholds")
            bands.append(dict(days=day, time=hours_label, rates=lines[0].split(" | ")))
            notes.extend(lines[1:])
    if rates.count("$") != sum(map(sum, expected)) or not notes:
        raise ValueError("Missing rate notes or unrecognised prices")
    if park in ("civic", "victoria") and not any("Closed" in item for item in operating):
        raise ValueError("Missing holiday exceptions")
    if park == "fanshawe" and not any("Public holidays" in item for item in operating):
        raise ValueError("Missing Fanshawe holiday hours")
    if park in ("fanshawe", "upper-queen") and not restrictions:
        raise ValueError("Missing access limits")
    return dict(name=title, bands=bands, rate_notes=notes, operating_hours=operating,
                restrictions=restrictions, address_and_entry=location, access_notes=access)


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("park", choices=PARKS)
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        slug = PARKS[args.park][0].lower().replace(" ", "-")
        url += "/" + slug + "-car-park"
        page = nzfetch.fetch_text(url, timeout=12, max_bytes=2_000_000, allowed_hosts={"at.govt.nz"})
        row = parse(page, args.park)
        meta = provenance(url, "Auckland Transport", licence=TERMS)
        meta.update(currency="NZD", time_zone="Pacific/Auckland", page_date=None, note=NOTE,
                    returned=1, total_bands=len(row["bands"]), paging_complete=True)
        return result_envelope([row], meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, "Auckland Transport"))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, "Auckland Transport"), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify AT parking schedule: {exc}", provenance(url, "Auckland Transport"))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        row, = data["results"]
        print(row["name"], "| NZD | Pacific/Auckland |", m["total_bands"], "band" if m["total_bands"] == 1 else "bands")
        print(NOTE)
        for band in row["bands"]:
            print(band["days"], band["time"], *band["rates"], sep=" | ")
        for key in ("rate_notes", "operating_hours", "restrictions", "address_and_entry", "access_notes"):
            for value in row[key]:
                print(key.replace("_", " "), value, sep=" | ")
        print(f"© Auckland Transport {m['source_url']} | retrieved {m['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
