#!/usr/bin/env python3
"""Read Hobart Airport's public parking prices by car park and duration."""
import html, re, unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

# A link can have several space-separated rel tokens.
PAGING = re.compile(r"""\srel\s*=\s*(?:["'][^"'<>]*\s|["']?)next(?=[\s"'/>])|page-numbers|pagination|load more""", re.I)

URL = "https://hobartairport.com.au/travellers/transport-and-parking/parking/"
OWNER = "Hobart International Airport Pty Ltd"
NOTE = ("Published table in AUD (assumed). Effective date unknown. "
        "Check boundary times and current rates with the airport.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def cells(row, tag):
    pattern = rf'<{tag} class="column-([0-9]+)">(.*?)</{tag}>'
    fields = re.findall(pattern, row, re.S)
    if re.sub(pattern, "", row, flags=re.S).strip():
        raise ValueError("Unexpected cell layout")
    if [int(n) for n, _ in fields] != list(range(1, len(fields) + 1)):
        raise ValueError("Missing or repeated column")
    return [" ".join(unescape(raw).split()) for _, raw in fields]


def band_key(label):
    # Compare equivalent spellings without changing the displayed duration.
    key = re.sub(r"\s*[-–]\s*", "-", label.strip().casefold())
    key = re.sub(r"\b0+(?=[0-9])", "", key)
    return re.sub(r"\b(min|hour|day)s$", r"\1", key)


def parking_slides(page):
    # Slides contain nested divs. Never borrow perks beyond a slide's closing tag.
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    for section in page.split('<div class="parking-slide swiper-slide">')[1:]:
        depth = 1
        for tag in re.finditer(r"</?div\b[^>]*>", section, re.I):
            depth += -1 if tag[0].startswith("</") else 1
            if not depth:
                yield section[:tag.start()]
                break


def terminal_details(page):
    """Pair walking labels only within a uniquely named parking slide."""
    details = {}
    for slide in parking_slides(page):
        title = re.findall(r'<h3 class="parking-slide__title"[^>]*>([^<]+)</h3>', slide)
        if len(title) != 1:
            continue
        name = plain(title[0]).removesuffix(" car park")
        perks = re.findall(r'<ul class="parking-perks">(.*?)</ul>', slide, re.S)
        if name in details or len(perks) != 1:
            details[name] = (None, None)
            continue
        labels = [" ".join(unescape(t).split()) for t in re.findall(r"<span>([^<]+)</span>", perks[0])]
        number = r"[0-9]+(?:[-–][0-9]+)?"
        walks = [t for t in labels if re.fullmatch(number + " minute walk", t)]
        distances = [t for t in labels if re.fullmatch(number + " metres from terminal", t)]
        details[name] = (walks[0] if len(walks) == 1 else None,
                         distances[0] if len(distances) == 1 else None)
    return details


def parse(page, query, meta):
    if (f'rel="canonical" href="{URL}"' not in page or "</html>" not in page
            or PAGING.search(page)):
        raise ValueError("Unexpected, incomplete or paged document")
    stamp, = re.findall(r'property="article:modified_time" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    if modified.tzinfo is None or modified > now:
        raise ValueError("Invalid modification time")
    warnings = [NOTE]
    meta.update(latest_data=stamp, latest_data_kind="page modification", warnings=warnings,
                currency="AUD", effective_date=None)
    table, = re.findall(r'id="parking-prices">\s*Parking prices\s*</h2>\s*<div[^>]*>\s*'
                        r'<table\b[^>]*>(.*?)</table>', page, re.S)
    pattern = r'<tr class="row-([0-9]+)">(.*?)</tr>'
    rows = re.findall(pattern, table, re.S)
    if (len(rows) < 3 or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>")
            or re.sub(r"</?t(?:head|body)\b[^>]*>", "", re.sub(pattern, "", table, flags=re.S)).strip()):
        raise ValueError("Incomplete price table")
    number, header = rows.pop(0)
    names = cells(header, "th")
    if (number != "1" or not names or names.pop(0) != "Duration of stay" or not names
            or len(set(n.casefold() for n in names)) != len(names)
            or any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9 -]*", n) for n in names)):
        raise ValueError("Unrecognised parking columns")
    rates = {name: [] for name in names}
    skipped, seen = [], set()
    # Count labels before accepting any rate. Even a later malformed row
    # can make an earlier duration ambiguous.
    durations = Counter(band_key(" ".join(unescape(label).split()))
                        for _, row in rows
                        for label in re.findall(r'<td class="column-1">(.*?)</td>', row, re.S))
    numbers = Counter(int(n) for n, _ in rows)
    previous = 1
    for number in sorted(numbers):
        if number > previous + 1:
            skipped.append(f"Missing table rows {previous + 1} to {number - 1}")
        previous = number
    for number, row in rows:
        try:
            values = cells(row, "td")
            if len(values) != len(names) + 1:
                raise ValueError("Wrong number of prices")
            band = values.pop(0)
            if durations[band_key(band)] > 1 or numbers[int(number)] > 1 or int(number) <= 1:
                raise ValueError(f"Ambiguous row or duration {band}")
            if not re.fullmatch(
                    r"[0-9]+(?:[-–][0-9]+)? (?:mins?|hours?|days?)|Each additional day \(or part thereof\)", band):
                raise ValueError("Unknown duration")
            seen.add(band)
        except ValueError as exc:
            skipped.append(f"Row {number}: {exc}")
            continue
        for name, value in zip(names, values):
            if re.fullmatch(r"FREE|\$[0-9]+(?:\.[0-9]{2})?", value):
                rates[name].append(dict(duration=band, price=value))
            else:
                skipped.append(f"Row {number} {band} {name}: unreadable rate")
    if not skipped and ("0-15 mins" not in seen or "Each additional day (or part thereof)" not in seen):
        skipped.append("Could not verify the shortest period or additional day rate")
    results = [dict(car_park=name, rates=values) for name, values in rates.items()
               if values and query in plain(name)]
    if not results:
        if any(query in plain(n) for n in names):
            raise ValueError("No readable prices for requested car park")
        raise Invalid("No matching car park. Published names: " + ", ".join(names))
    details = terminal_details(page)
    for park in results:
        walk, distance = details.get(plain(park["car_park"]), (None, None))
        park.update(walk_time=walk, terminal_distance=distance)
        if not walk or not distance:
            warnings.append(f"Could not verify all terminal walking details for {park['car_park']}.")
    if now - modified > timedelta(days=366):
        warnings.append("Page last modified over a year ago. Prices may be stale.")
    meta.update(total_parks=len(names), returned=len(results), paging_complete=True,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
    return result_envelope(results, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--park", help="Part of the published name, e.g. Long Term")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER)
    try:
        args = parser.parse_args(argv)
        query = re.sub(r" (?:car ?park|parking)$", "", plain(args.park))
        if args.park is not None and not query:
            raise Invalid("Provide a car park name or omit --park")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"hobartairport.com.au"}, timeout=15, max_bytes=500000)
        if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Redirect changed the requested page")
        page = raw.decode("utf-8", "replace")
        meta = provenance(URL, OWNER)
        data = parse(page, query, meta)
    except Invalid as exc:
        data = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        data = error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        data = error_envelope(6, f"Cannot verify parking prices: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "modified", meta["latest_data"], "retrieved", meta["retrieved_at"])
        print(meta["returned"], "of", meta["total_parks"], "car parks")
        print(*meta["warnings"], sep="\n")
        for issue in meta["skipped"]:
            print("Partial table:", issue)
        for park in data["results"]:
            print(park["car_park"])
            for key in ("walk_time", "terminal_distance"):
                if park[key]:
                    print(park[key])
            for rate in park["rates"]:
                print(rate["duration"], rate["price"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
