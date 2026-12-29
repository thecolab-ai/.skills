#!/usr/bin/env python3
"""Read the two daily schedules in Dreamworld's Gold Coast park calendar."""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.dreamworld.com.au"
URL = "https://" + HOST + "/park-information/park-calendar/"
PARKS = {"dreamworld": ("Dreamworld", 1), "whitewaterWorld": ("WhiteWater World", 2)}
AEST = timezone(timedelta(hours=10), "AEST")
NOTE = ("Published schedule only. Queensland AEST (UTC+10:00) year-round. Calendar revision and "
        "live operation unknown. The page modification date may differ from schedule updates.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def day(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\d", value):
        raise ValueError("Expected YYYY-MM-DD")
    return date.fromisoformat(value)


def clock(label):
    return datetime.strptime(label, "%I:%M %p").time()


def schedule(item, tag, when):
    name, number = PARKS[tag]
    if (item.get("whichPark") != number or type(item.get("whichPark")) is not int
            or item.get("day") != when.strftime("%A")):
        raise ValueError("Park or weekday mismatch")
    label = item.get("tradingHoursString")
    if item.get("isOpen") is False:
        if label != "Closed" or (item.get("openTime"), item.get("closeTime")) != ("00:00:00", "00:00:00"):
            raise ValueError("Ambiguous closure")
        opened = closed = last = None
    else:
        pattern = r"((?:1[0-2]|[1-9]):[0-5]\d [AP]M)"
        match = re.fullmatch(rf"{pattern} until {pattern} \(last entry {pattern}\)", label if isinstance(label, str) else "")
        if not match or item.get("isOpen") is not True:
            raise ValueError("Unexpected hours label")
        opened, closed, last = map(clock, match.groups())
        if (opened.isoformat() != item.get("openTime") or closed.isoformat() != item.get("closeTime")
                or not opened <= last <= closed or opened == closed):
            raise ValueError("Conflicting opening, closing or last entry times")
        opened, closed, last = [v.isoformat(timespec="minutes") for v in (opened, closed, last)]
    return dict(park=name, date=when.isoformat(), weekday=item["day"], schedule=label,
                scheduled_open=item["isOpen"], opening=opened, closing=closed, last_entry=last)


class AmbiguousRecord:
    """Keep possible dates so a competing row cannot silently win."""

    def __init__(self, pairs):
        self.dates = [value for key, value in pairs if key == "theDate"]


def unique_fields(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        if ("theDate" in values or "whichPark" in values) and "opening_hours" not in values:
            return AmbiguousRecord(pairs)
        raise ValueError("Conflicting or repeated park fields")
    return values


def record_dates(item):
    if isinstance(item, AmbiguousRecord):
        return {v for v in item.dates if isinstance(v, str)}
    if isinstance(item, dict) and isinstance(item.get("theDate"), str):
        return {item["theDate"]}
    return set()


def extract(page):
    if (f'rel="canonical" href="{URL}"' not in page or "</html>" not in page
            or re.search(r"""\srel\s*=\s*(?:"[^"]*\bnext\b[^"]*"|'[^']*\bnext\b[^']*'|next\b)|class="pagination""",
                         page, re.I)):
        raise ValueError("Changed, paged or truncated park calendar")
    chunks = re.findall(r"self\.__next_f\.push\((\[1,.*?\])\)</script>", page, re.S)
    values = [json.loads(chunk) for chunk in chunks]
    if not values or any(len(v) != 2 or not isinstance(v[1], str) for v in values):
        raise ValueError("Calendar data missing")
    stream = "".join(v[1] for v in values)
    data = {}
    for key, (name, _) in PARKS.items():
        anchor, = re.finditer(rf'"{key}"\s*:\s*', stream)
        obj, _ = json.JSONDecoder(object_pairs_hook=unique_fields).raw_decode(stream[anchor.end():])
        if not isinstance(obj, dict):
            raise ValueError("Invalid park object")
        hours = obj.get("opening_hours")
        if obj.get("name") != name or not isinstance(hours, dict) or set(hours) != {"opening_hours"}:
            raise ValueError("Changed park or schedule fields")
        records = hours["opening_hours"]
        if not isinstance(records, list):
            raise ValueError(f"No schedule for {name}")
        data[key] = records
    return data


def parse(page, start, end, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    data = extract(page)
    if not any(data.values()) and re.search(r"service unavailable|unable to load|failed to load", page, re.I):
        raise ValueError("Cannot verify empty schedules")
    modified, = re.findall(r'<script id="json-ld-web-page"[^>]*>.*?"dateModified":"([^"]+)".*?</script>', page, re.S)
    if day(modified) > today:
        raise ValueError("Future page date")
    valid, skipped, coverage = {}, [], {}
    for key, items in data.items():
        name = PARKS[key][0]
        counts = Counter(value for item in items for value in record_dates(item))
        seen = set()
        positions = {}
        for pos, item in enumerate(items, 1):
            when = None
            try:
                if isinstance(item, AmbiguousRecord):
                    dates = record_dates(item)
                    if len(dates) == 1:
                        when = day(next(iter(dates)))
                        seen.add(when)
                    raise ValueError("Conflicting or repeated park fields")
                if not isinstance(item, dict):
                    raise ValueError("Invalid calendar record")
                when = day(item.get("theDate"))
                seen.add(when)
                if counts[item["theDate"]] > 1:
                    raise ValueError("Duplicate schedule date")
                valid[when, name] = schedule(item, key, when)
                positions[when] = pos
            except ValueError as exc:
                skipped.append(dict(park=name, position=pos, date=when.isoformat() if when else None, reason=str(exc)))
        if seen and max(seen) < today:
            for when, pos in positions.items():
                del valid[when, name]
                skipped.append(dict(park=name, position=pos, date=when.isoformat(), reason="Expired calendar"))
        coverage[name] = dict(first=min(seen).isoformat() if seen else None,
                              last=max(seen).isoformat() if seen else None, total=len(items))
    rows, unknown = [], []
    for i in range((end - start).days + 1):
        when = start + timedelta(days=i)
        for name, _ in PARKS.values():
            if (when, name) in valid:
                rows.append(valid[when, name])
            else:
                unknown.append(dict(park=name, date=when.isoformat()))
    if not rows and any(data.values()):
        if skipped:
            raise ValueError("No verifiable hours in the requested period")
        raise Invalid(f"No matching schedule dates. Published ranges: {coverage}")
    empty = [name for name, info in coverage.items() if not info["first"]]
    note = NOTE + (" No hours listed. Opening status unknown for " + ", ".join(empty) if empty else "")
    return rows, dict(latest_data=modified, coverage=coverage, total=sum(map(len, data.values())),
                      returned=len(rows), unknown=unknown, skipped=skipped, skipped_count=len(skipped),
                      partial=bool(unknown or skipped), paging_complete=True, timezone="Australia/Brisbane",
                      includes_past_dates=start < today, note=note)


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=6500000,
                                        expect_json=False)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested source")
    return raw.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("date", type=day, metavar="YYYY-MM-DD", nargs="?", default=datetime.now(AEST).date())
    parser.add_argument("--through", type=day, metavar="YYYY-MM-DD", help="inclusive end, up to 31 days")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        end = args.through or args.date
        if not 0 <= (end - args.date).days < 31:
            raise Invalid("Choose one to 31 consecutive dates")
        page = fetch(URL)
        rows, info = parse(page, args.date, end, datetime.now(AEST).date())
        meta = provenance(URL, "Dreamworld", licence="© Coast Entertainment Operations Limited. Non-commercial use.")
        meta.update(**info)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, "Dreamworld"))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Park calendar unavailable. {exc}", provenance(URL, "Dreamworld"),
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify park calendar. {exc}", provenance(URL, "Dreamworld"))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, m["retrieved_at"], file=sys.stderr)
    else:
        print(URL, "page modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "park dates on one page.", m["note"])
        if m["includes_past_dates"]:
            print("Includes past dates.")
        if m["partial"]:
            print("Partial. Unknown park dates", m["unknown"], "Skipped", m["skipped_count"], m["skipped"])
        for row in data["results"]:
            print(row["date"], row["weekday"], row["park"], row["schedule"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
