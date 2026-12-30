#!/usr/bin/env python3
"""Search Steam Incorporated heritage rail listings."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

URL = "https://steaminc.org.nz/book-train-trip/"
OWNER = "Steam Incorporated"
NOTE = ("Index only. Past flags concern only the headline date. Extra departures may have different times. Headline fares can depend on "
        "boarding point or package. Availability, final fares and current operation unknown.")

# HTML rel is a space-separated list of link types.
NEXT_REL = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def dated(label, today):
    if re.fullmatch(r"Various Departures through \d{4}", label):
        return dict(date_label=label, listed_date=None, date_passed=None)
    simple = re.sub(r"(?<=\d)(?:th|st|nd|rd)\b", "", label)
    day = datetime.strptime(simple, "%A %d %B %Y").date()
    if not simple.startswith(day.strftime("%A") + " "):
        raise ValueError("Weekday and date disagree")
    return dict(date_label=label, listed_date=day.isoformat(), date_passed=day < today)


def feature(block, today):
    if block.count("TourDetails") != 1 or block.count("TicketPrices") != 1 or block.count("<h3") != 1:
        raise ValueError("Unexpected feature card")
    path, = re.findall(r'<div class="TicketLink2"><a href="/book-train-trip/([\w-]+/)"', block)
    title, = re.findall(r"<h3>(.*?)</h3>", block)
    prices, = re.findall(r'<div class="TicketPrices">(.*?)</div>', block)
    cells = re.findall(r'<p class="(\w+)">(.*?)</p>', prices)
    fields = [k for k, _ in cells]
    expected = ["adultPrice", "childPrice"]
    if fields not in (expected, expected + ["familyPrice", "familysub"]) or prices.count("<p") != len(cells):
        raise ValueError("Price labels changed")
    fares = {}
    for key, raw in cells:
        if key == "familysub":
            fares["family_definition"] = clean(raw)
            continue
        price, group = [s.strip() for s in clean(raw).split("/")]
        if key != group.lower() + "Price" or not re.fullmatch(r"Varies|(?:from )?\$\d+(?:\.\d\d)?", price):
            raise ValueError("Unknown headline price")
        fares[group.lower()] = price
    timing, = re.findall(r"<hr /> (.*?) <hr />", block)
    date, departure, arrival = [clean(p) for p in re.findall(r"<p>(.*?)</p>", timing)]
    depart = departure.removeprefix("Departs:").strip()
    arrive = arrival.removeprefix("Arrives:").strip()
    if (not departure.startswith("Departs:") or not arrival.startswith("Arrives:")
            or not all((depart, arrive, clean(title), *fares.values()))):
        raise ValueError("Missing card data")
    upcoming = None
    if "upcoming departures" in clean(block).casefold():
        line, = [clean(p) for p in re.findall(r"<p>(.*?)</p>", block)
                 if "upcoming departures" in clean(p).casefold()]
        if not re.fullmatch(r"Upcoming departures: .+", line):
            raise ValueError("Incomplete additional departures")
        upcoming = line
    description = clean(block.split("<hr />", 2)[2]).replace(upcoming or "", "").strip()
    return dict(section="featured", description=description, upcoming_departures=upcoming, title=clean(title),
                details_url=URL + path, headline_fares=fares, departure=depart, arrival=arrive, **dated(date, today))


def announcement(block, today):
    match = re.fullmatch(r"<h3>(.*?)</h3> <p>(.*?)</p>", block.strip())
    if not match or block.count("<p") != 1 or block.count("</p>") != 1 or not clean(match[1]):
        raise ValueError("Missing announcement title or date")
    return dict(section="announcement", title=clean(match[1]), **dated(clean(match[2]), today))


def date_text(value):
    return re.sub(r"(?<=\d)(?:th|st|nd|rd)\b", "", plain(value))


def matches(row, query):
    description = row.pop("description", "")
    if not query:
        return True
    fields = [k for k in ("title", "departure", "arrival") if query in plain(row.get(k))]
    # A search for 3 April must not pick up 13th or 23rd April.
    pattern = r"(?<!\d)" + re.escape(date_text(query)) + r"(?!\d)"
    fields.extend(k for k in ("date_label", "upcoming_departures") if re.search(pattern, date_text(row.get(k))))
    for sentence in re.split(r"(?<=[.!?]) +", description):
        if query in plain(sentence):
            fields.append("description")
            row["description_match"] = sentence
            break
    row["matched_fields"] = fields
    return bool(fields)


def parse(page, query, today):
    page = " ".join(page.split())
    if page.count("</html>") != 1 or NEXT_REL.search(page) or re.search(r"[?&]page=\d", page, re.I):
        raise ValueError("Incomplete or paged listing")
    (stamp, label), = re.findall(r'Last modified: <time datetime="([0-9-]+)">([^<]+)</time>', page)
    modified = datetime.strptime(label, "%d %B %Y").date()
    if stamp != modified.isoformat() or modified > today:
        raise ValueError("Unverifiable index date")
    listing, = re.findall(r'<div class="FeatureTours">(.*?)<div id="Newsletter">', page)
    first, future = listing.split('<div class="FutureTravels">')
    heading, *cards = first.split('<div class="Tour">')
    if not cards and not re.fullmatch(
            r'(?:<h2>Feature tours</h2> <hr /> )?</div>(?: </div> <div class="col-md-4 col-md-offset-1">)?',
            first.strip()):
        raise ValueError("Unverified featured section")
    if any(tag in heading for tag in ("TourDetails", "<h3", "TicketPrices")):
        raise ValueError("Unexpected feature list")
    if any(block.count('class="TourDetails"') > 1 for block in cards):
        raise ValueError("Missing feature card boundary")
    future = future.strip()
    header = "<h3>Coming up next...</h3> <p></p>"
    if not future.startswith(header) or not future.endswith("</div>"):
        raise ValueError("Changed future list")
    content = future[len(header):-len("</div>")].strip()
    if content and not content.startswith("<h3>"):
        raise ValueError("Unexpected announcement content")
    announcements = re.split(r"(?=<h3>)", content)[1:]
    rows, skipped, seen = [], [], set()
    query = plain(query)
    for section, blocks, reader in (("featured", cards, feature), ("announcement", announcements, announcement)):
        for index, block in enumerate(blocks):
            try:
                if "\ufffd" in clean(block):
                    raise ValueError("Unreadable listing text")
                row = reader(block, today)
                key = row["title"], row["date_label"]
                if key in seen:
                    raise ValueError("Duplicate listing")
                seen.add(key)
                if matches(row, query):
                    rows.append(row)
            except (ValueError, OverflowError) as exc:
                title = re.search(r"<h3>(.*?)</h3>", block)
                skipped.append(dict(section=section, index=index, title=clean(title[1]) if title else None,
                                    reason=str(exc)))
    if not cards and not announcements:
        raise ValueError("No verifiable tours or announcements on the index")
    meta = provenance(URL, OWNER, licence="© Steam Inc. No open licence identified.", latest_data=stamp)
    warning = NOTE
    if not cards:
        warning += " No featured tours listed. Other departures unknown."
    if not announcements:
        warning += " No announcements listed. Future dates unknown."
    meta.update(total=len(cards) + len(announcements), returned=len(rows), paging_complete=True,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, timezone="Pacific/Auckland",
                local_date=today.isoformat(), units="Dollars ($), currency code unspecified on index",
                warning=warning)
    if skipped and not rows:
        return error_envelope(6, "Skipped listings prevent verification of this search", meta)
    if not rows:
        raise InputError("No matching text on the index. Other departures unknown.")
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--find", help="Title, station, date, additional departure or description text")
    parser.add_argument("--json", action="store_true")
    url, owner = URL, OWNER
    try:
        args = parser.parse_args(argv)
        if args.find is not None and not plain(args.find.strip()):
            raise InputError("Provide a nonblank search")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"steaminc.org.nz"}, timeout=12, max_bytes=500000)
        if final.split("#", 1)[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Redirect changed the requested source")
        page = raw.decode("utf-8", "replace")
        data = parse(page, (args.find or "").strip(), nztime.now().date())
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"network error: {exc}" if code in (4, 5) else f"Cannot verify tour index: {exc}"
        if code == 2:
            message = str(exc)
        if code == 4:
            message += ". The site can refuse cloud servers. Try a home connection."
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, owner),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(meta["licence"], url, "retrieved", meta["retrieved_at"])
        print("Updated", meta["latest_data"], "Pacific/Auckland |", meta["warning"])
        print(meta["returned"], "of", meta["total"])
        print(meta["units"], "Local date", meta["local_date"])
        if meta["partial"]:
            print("Skipped", meta["skipped_count"], meta["skipped"])
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        for row in data["results"]:
            print(row["section"], row["title"], row["date_label"], "(past date)" if row["date_passed"] else "")
            if row.get("matched_fields"):
                print("Matched", ", ".join(row["matched_fields"]))
            if row.get("description_match"):
                print("Description, stops unconfirmed |", row["description_match"])
            if row["section"] == "featured":
                if row["upcoming_departures"]:
                    print(row["upcoming_departures"])
                print(row["departure"], "to", row["arrival"], row["headline_fares"], row["details_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
