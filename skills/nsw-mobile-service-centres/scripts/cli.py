#!/usr/bin/env python3
"""Find dated Service NSW mobile stops by town or postcode."""
import html, re, unicodedata
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

# rel can contain several space-separated link types.
NEXT_PAGE = re.compile(r"""(?<![\w-])rel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>]|$)""", re.I)

HOST = "www.service.nsw.gov.au"
URL = "https://www.service.nsw.gov.au/mobile-service-centres/all-mobile-service-centre-routes"
COUNT = "https://www.service.nsw.gov.au/jsonapi/snsw_location/mobile_store?" + urlencode({
    "filter[status][value]": "1", "fields[snsw_location--mobile_store]": "title", "page[limit]": 1})
CREDIT = "© State of New South Wales (Service NSW) 2025. CC BY 4.0 with exceptions. Selected and reformatted."
NOTICE = ("Local dates and hours as listed. The schedule can change at short notice. "
          "Confirm details with Service NSW. Availability and unlisted visits unknown.")
CLOCK = r"([0-9]{1,2}(?::[0-9]{2})?[ap]m)"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def request_key(url):
    parts = urlsplit(url)
    return (parts.scheme, parts.netloc.lower(), parts.path.removesuffix("/"),
            sorted(parse_qsl(parts.query, keep_blank_values=True)))


def fetch_json(url):
    body, _, final = nzfetch.fetch_bytes(
        url, accept="application/json,*/*", expect_json=True,
        allowed_hosts={HOST}, timeout=15, max_bytes=50_000)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the API endpoint or query")
    return json.loads(body.decode("utf-8"))


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=800_000)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def clock(label):
    return datetime.strptime(label, "%I:%M%p" if ":" in label else "%I%p").time()


def visit(label, year, now, town):
    match = re.fullmatch(r"(\w+ \d+ \w+) " + CLOCK + " to " + CLOCK, label)
    if not match:
        raise ValueError("Unrecognised visit date or hours")
    day = datetime.strptime(match[1] + " " + year, "%A %d %B %Y").date()
    if day.strftime("%A") != match[1].split()[0]:
        raise ValueError("Weekday and visit date disagree")
    start, end = clock(match[2]), clock(match[3])
    if start >= end:
        raise ValueError("Inconsistent opening hours")
    zone = {"Broken Hill": "Australia/Broken_Hill", "Lord Howe Island": "Australia/Lord_Howe"}.get(
        town, "Australia/Sydney")
    return dict(published=label, date=day.isoformat(), timezone=zone, past=day < now.astimezone(ZoneInfo(zone)).date(),
                unusual_hours=start.hour < 6 or end.hour >= 22)


def parse(page, now):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if (page.count("<table") != 1 or "</html>" not in page or "\ufffd" in page or
            NEXT_PAGE.search(page) or re.search(r"pager__item|load more", page, re.I)):
        raise ValueError("Incomplete or paged schedule")
    stamp, = re.findall(r'"dateModified":\s*"([^"]+)"', page)
    modified = datetime.fromisoformat(stamp)
    if modified.tzinfo is None or modified > now:
        raise ValueError("Missing or future page revision")
    (year, body), = re.findall(
        r"<thead><tr><th>Location</th><th>(20\d\d) Dates</th><th>Venue</th><th>Postcode</th></tr></thead>"
        r"<tbody>(.*?)</tbody></table>", page, re.S)
    local_year = now.astimezone(ZoneInfo("Australia/Sydney")).year
    if int(year) > local_year + 1:
        raise ValueError("Unexpected schedule year")
    records = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if not records and re.search(r"service unavailable|unable to load|failed to load|under maintenance", page, re.I):
        raise ValueError("Schedule unavailable")
    if ((not records and body.strip()) or len(records) != body.count("<tr")
            or sum(row.count("<td") for row in records) != body.count("<td")):
        raise ValueError("Missing schedule rows")
    listings, skipped = [], []
    postcodes = defaultdict(set)
    unique = set()
    for position, row in enumerate(records, 1):
        cells = re.findall(r'<td data-label="([^"]+)">(.*?)</td>', row, re.S)
        fields = dict(cells)
        town = clean(fields.get("Location", ""))
        venue = clean(fields.get("Venue", ""))
        postcode = clean(fields.get("Postcode", ""))
        # Keep each published date in the map count, even if its venue or hours are unreadable.
        columns = [k for k, v in cells]
        valid = columns == ["Location", year + " Dates", "Venue", "Postcode"] and row.count("<td") == 4
        dates = fields.get(year + " Dates")
        if dates is None:
            # Use position only to count skips, never to verify a visit.
            raw_cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
            dates = raw_cells[1] if len(raw_cells) == 4 else ""
        if valid and town and re.fullmatch("[0-9]{4}", postcode):
            postcodes[town].add(postcode)
        for text in re.split(r"<br\s*/?>", dates):
            label = clean(text)
            try:
                if not valid:
                    raise ValueError("Changed column order")
                if not town or not venue or not re.fullmatch("[0-9]{4}", postcode):
                    raise ValueError("Incomplete venue")
                item = visit(label, year, now, town)
                key = town, venue, item["published"]
                if key in unique:
                    raise ValueError("Repeated visit")
            except ValueError as exc:
                skipped.append(dict(position=position, town=town or None, postcode=postcode or None,
                                    published=label or None, reason=str(exc)))
                continue
            unique.add(key)
            listings.append(dict(town=town, venue=venue, postcode=postcode, **item))
    for item in listings:
        item["town_postcodes"] = sorted(postcodes[item["town"]])
    return stamp, sorted(listings, key=lambda x: (x["date"], x["town"])), skipped


def town_name(label):
    return re.sub(r"^st\. ", "st ", plain(label))


def matches_town(term, label):
    # Some stops append a venue to the town, separated by a spaced dash.
    base = re.split(r"\s[-‐‑‒–—―−]\s", label, 1)[0]
    return term in (town_name(label), town_name(base))


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("place", type=str.strip, help="exact town (ignoring case) or published postcode")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if not plain(args.place):
            raise Invalid("Enter a town or postcode")
        page = fetch_text(URL)
        now = datetime.now(timezone.utc)
        stamp, listings, skipped = parse(page, now)
        response = fetch_json(COUNT)
        count = response["meta"]["count"]
        if type(count) is not int or count != len(listings) + len(skipped):
            raise ValueError("Visit count disagrees with Service NSW map")
        # A later map page has the same total. Verify the one-row count query itself.
        if ("errors" in response or "error" in response
                or request_key(response["links"]["self"]["href"]) != request_key(COUNT)):
            raise ValueError("Unexpected Service NSW map response")
        if count:
            sample = response["data"]
            if (not isinstance(sample, list) or len(sample) != 1
                    or sample[0]["type"] != "snsw_location--mobile_store"):
                raise ValueError("Unverified mobile store sample")
        elif (set(response) != {"jsonapi", "data", "meta", "links"} or response["data"] != []
              or response["meta"] != {"count": 0} or response["jsonapi"]["version"] != "1.1"
              or set(response["links"]) != {"self"}):
            raise ValueError("Unverified empty mobile store feed")
        term = town_name(args.place)
        rows = [r for r in listings if args.place == r["postcode"] or matches_town(term, r["town"])]
        meta = provenance(URL, "Service NSW", licence=CREDIT, latest_data=stamp)
        meta.update(count_url=COUNT, listed=count, returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if skipped and not rows:
            return error_envelope(6, "Cannot verify a match. Skipped visits may match this search.", meta)
        if listings and not rows:
            raise Invalid("No matching mobile listing. Visits unknown. Try a full town name or postcode.")
        warning = NOTICE
        if (now - datetime.fromisoformat(stamp)).days > 180:
            warning += " Schedule revision over 180 days old. Visits may be outdated."
        if not listings:
            warning += " No visits listed. Future dates unknown."
        elif all(r["past"] for r in rows):
            warning += " Only past visits listed for this search. Future dates unknown."
        if any(len(r["town_postcodes"]) > 1 for r in rows):
            warning += " Multiple postcodes listed for a town. Correct postcode unknown. Search by town for all visits."
        if any(r["unusual_hours"] for r in rows):
            warning += " Unusual hours as printed. Intended times unknown."
        if skipped:
            warning += " Partial schedule. Some visits could not be verified."
        meta["warning"] = warning
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, "Service NSW"))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, "Service NSW"), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, ZoneInfoNotFoundError) as exc:
        return error_envelope(6, f"Cannot verify mobile visits: {exc}", provenance(URL, "Service NSW"))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, URL, "retrieved", m["retrieved_at"], "updated", m["latest_data"])
        print(m["returned"], "of", m["listed"], "visits |", m["warning"])
        for r in data["results"]:
            print(r["date"], r["published"], r["timezone"], r["town"], r["venue"], r["postcode"],
                  "past" if r["past"] else "", sep=" | ")
    if "--json" not in argv and m.get("partial"):
        print("Skipped visits", m["skipped_count"], m["skipped"], file=sys.stderr)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
