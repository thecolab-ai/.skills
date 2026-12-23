#!/usr/bin/env python3
"""Read Umart's Australian store directory and listed closures."""
import argparse
import html
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.umart.com.au/help/store-locations-opening-hours-928"
ZONES = {"ACT": "Australia/Sydney", "NSW": "Australia/Sydney", "QLD": "Australia/Brisbane",
         "SA": "Australia/Adelaide", "TAS": "Australia/Hobart", "VIC": "Australia/Melbourne",
         "WA": "Australia/Perth", "NT": "Australia/Darwin"}
DAYS = ["Mon-Fri:", "Saturday:", "Sunday:", "Public Holiday:"]
NOTE = "Store-local schedules only. No update date. Check notices and reopening dates separately."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def branch(state, markup):
    # The hidden map popup duplicates the directory entry.
    visible = markup.split('<div id="content-string-')[0]
    values = [plain(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", visible, re.S) if plain(p)]
    require(values and state in ZONES, "Invalid store name or state")
    name = values.pop(0)
    address = None
    if values and re.search(rf"\b{state}\b.*\b\d{{4}}$", values[0]):
        address = values.pop(0)
    if values and values[0].startswith("Phone:"):
        values.pop(0)
    hours = None
    if DAYS[0] in values:
        pos = values.index(DAYS[0])
        require(address and values[pos:pos+4] == DAYS and len(values) == pos+8,
                f"Changed opening hours for {name}")
        times = values[pos+4:]
        clock = r"(?:1[0-2]|[1-9])(?::[0-5]\d)?[ap]m"
        require(all(re.fullmatch(rf"Closed|{clock} - {clock}", t) for t in times),
                f"Unexpected times for {name}")
        hours = dict(zip(("mon_fri", "saturday", "sunday", "public_holiday"), times))
        values = values[:pos]
    closure = None
    if values:
        notice = " ".join(values)
        if re.match(r"Closed for Renovations?\.", notice, re.I):
            closure = "Closed for renovations"
        else:
            holiday = re.match(r"(?:Closed )?closed for the holidays, re-opening (\d{1,2} \w+ \d{4})\.", notice, re.I)
            require(holiday, f"Unrecognised notice for {name}")
            closure = "Holiday closure, listed reopening " + holiday[1]
    require(hours or closure, f"Missing schedule for {name}")
    return dict(name=name, state=state, timezone=ZONES[state], address=address, hours=hours,
                closure_notice=closure, dated_closures=[])


def add_holidays(prefix, stores):
    if "Upcoming Public Holiday" not in prefix:
        require("closed stores:" not in prefix, "Unrecognised holiday heading")
        return False
    section = prefix.rsplit("Upcoming Public Holiday", 1)[1]
    entries = re.findall(r"<strong>(.*?)</strong>\s*<ul[^>]*>(.*?)</ul>", section, re.S)
    require(entries and len(entries) == section.count("<strong"), "Incomplete holiday list")
    for title, body in entries:
        notice = plain(title)
        require(re.match(r"\d{1,2} [A-Za-z]{3} \d{4} ", notice), "Unknown closure date format")
        groups = re.findall(r"<li>(.*?)</li>", body, re.S)
        require(groups and len(groups) == body.count("<li"), "Missing holiday details")
        for group in groups:
            state, sep, names = plain(group).partition(" closed stores: ")
            require(sep and state in ZONES, "Unknown holiday group")
            for name in names.split(","):
                store = stores.get((state, name.strip()))
                require(store, f"Unknown holiday store in {state}")
                store["dated_closures"].append(notice)
    require(section.count("closed stores:") == sum(len(re.findall("<li>", b)) for _, b in entries),
            "Unmatched holiday closures")
    return True


def directory(text):
    first = text.find('class="store-state-p"')
    end = text.find("</table>", first)
    require(0 < first < end and "</html>" in text[end:], "Missing or truncated directory")
    table = text[first:end]
    states = re.findall(r'class="store-state-p" data-state="([a-z]+)"', table)
    rows = re.findall(r'<tr class="store-state-([a-z]+) store-tr"[^>]*data-store_id="(\d+)"[^>]*>(.*?)</tr>',
                      table, re.S)
    require(rows and len(rows) == text.count("data-store_id=") == len({r[1] for r in rows}),
            "Incomplete or repeated store rows")
    require(set(states) == {r[0] for r in rows}, "State list differs from store rows")
    stores = {}
    for state, _, markup in rows:
        store = branch(state.upper(), markup)
        key = store["state"], store["name"]
        require(key not in stores, "Duplicate branch")
        stores[key] = store
    listed = add_holidays(text[:first], stores)
    return list(stores.values()), listed


def lookup(args):
    text = nzfetch.fetch_text(URL, timeout=10, allowed_hosts={"www.umart.com.au"}, max_bytes=2_000_000)
    rows, listed = directory(text)
    matches = [r for r in rows if (not args.state or r["state"] == args.state)
               and (args.query in r["name"].casefold() or args.query in (r["address"] or "").casefold())]
    if not matches:
        raise InputError("No matching Umart store. Check the branch, address or state.")
    return matches, dict(directory_total=len(rows), total=len(matches), complete=True,
                         holiday_list_present=listed, note=NOTE, latest_data=None)


def render(doc):
    meta = doc["meta"]
    print(f"Umart • {meta['retrieved_at']} • {URL}")
    print(f"{meta['total']} of {meta['directory_total']} stores. {NOTE}")
    if not meta["holiday_list_present"]:
        print("Holiday list unavailable")
    for row in doc["results"]:
        print(f"{row['name']} ({row['state']}, {row['timezone']}) • {row['address'] or 'address unavailable'}")
        if row["closure_notice"]:
            print("  " + row["closure_notice"])
        if row["hours"]:
            print("  " + " | ".join(f"{d} {v}" for d, v in zip(DAYS, row["hours"].values())))
        for notice in row["dated_closures"]:
            print("  Listed closure: " + notice)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", default=None, help="Branch or address substring")
    parser.add_argument("--state", type=str.upper, choices=sorted(ZONES))
    parser.add_argument("--json", action="store_true")
    retry = None

    def metadata():
        return provenance(URL, "Umart Online", licence="© Umart Online. All rights reserved.")

    try:
        args = parser.parse_args(argv)
        if args.query is not None and not args.query.strip():
            raise InputError("Enter a non-empty branch name or address")
        args.query = (args.query or "").strip().casefold()
        rows, info = lookup(args)
        code = 0
        doc = result_envelope(rows, dict(metadata(), **info))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked, try a home connection: {exc}"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Invalid reply: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except ValueError as exc:
        code, message = 6, f"Unexpected Umart page: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({URL})", file=sys.stderr)
    else:
        render(doc)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
