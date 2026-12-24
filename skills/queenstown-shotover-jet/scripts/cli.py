#!/usr/bin/env python3
"""Read Shotover Jet pass prices, ordinary trip times and passenger conditions."""
import argparse
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "Shotover Jet"
HOST = "www.shotoverjet.com"
BASE = "https://" + HOST
TERMS = BASE + "/terms-and-conditions/"
FAQ = BASE + "/experience/faqs/"
PASSES = {key: BASE + "/prices/" + key + "/" for key in ("individual", "family-pass")}
HIDDEN = re.compile(r"<(?:del|s|strike|script|style|template|noscript)\b|line-through|\bhidden\b|"
                    r"display\s*:\s*none|visibility\s*:\s*collapse|opacity\s*:\s*0\b", re.I)


def require(ok):
    if not ok:
        raise ValueError("Unverified field")


def clean(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def one(pattern, text):
    value, = re.findall(pattern, text, re.S)
    return value


def fetch(url):
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, same_page=True)
    require(page.count("</html>") == 1)
    empty_page.no_next_page(page)
    require(one(r'<link rel="canonical" href="([^"]+)"', page) == url)
    return page


def paragraphs(page):
    return "\n".join(clean(p) for p in re.findall(r"<(?:p|li)\b[^>]*>.*?</(?:p|li)>", page, re.S)
                     if not HIDDEN.search(unescape(p)) and "\ufffd" not in p)


def check_in(text, location, street):
    # Compare arrival instructions only. The FAQ also gives total visit times.
    records = re.findall(location + r" \(\s*(\d+ " + street + r")(?:, Queenstown)?\s*\) "
                         r"([1-9]\d*) minutes before([^.\n]*)\.", text)
    endings = {end.strip() for _, _, end in records}
    expected = {"your ride time", "your ride", "your booked time"} if location == "Station Building" else {"your ride time", ""}
    require(endings == expected)
    pair, = {(address, minutes) for address, minutes, _ in records}
    return pair


def conditions(faq):
    text = paragraphs(faq)
    adult, start, end = one(r"Adult fares apply from age (\d+)\. Child fares apply to passengers aged (\d+)–(\d+)\.", text)
    limit, paying = one(r"Children under (\d+) must travel in the same boat as a fare-paying adult \(aged (\d+)\+\)", text)
    older, high, guardian = one(r"Children aged (\d+)-(\d+) may ride without an adult, but a parent or guardian "
                                r"\(aged (\d+)\+\) must be physically present at the river base", text)
    height, raised = one(r"The minimum height is ([\d.]+) metre\. In higher river conditions this may be extended to "
                         r"([\d.]+) metres for safety", text)
    require(adult == paying == guardian and high == end and older == limit and int(end) + 1 == int(adult)
            and 0 < int(start) < int(limit) <= int(end) and 0 < float(height) < float(raised))
    require(f"Children under {start} can ride for free as long as they meet height requirements." in text
            and "Infant tickets are free but must be added at the time of booking - they cannot be added at check-in." in text)
    shuttle, lead = check_in(text, "Station Building", "Shotover Street")
    base, early = check_in(text, "river base", "Arthurs Point Road")
    require("a complimentary shuttle runs from central Queenstown for selected departure times." in text
            and "Your booked time is your jet boat ride departure time" in text
            and re.search(r"operate every day of the year \(weather permitting\s*\) excluding Christmas Day", text))
    return dict(adult_from=int(adult), child_ages=f"{start}-{end}",
                infants=f"Under {start} free. Infant ticket required at booking, unavailable at check-in.",
                supervision=f"Under {limit} with a fare-paying adult {paying}+ in the same boat. "
                            f"Ages {older}-{high} may ride alone with parent or guardian {guardian}+ present at river base.",
                height=f"Minimum {height} m, may rise to {raised} m with river conditions. Applies to infants too.",
                days="Daily weather permitting, except Christmas Day.",
                check_in="Minutes before booked ride departure. Late arrival may forfeit seat without refund.",
                self_drive=f"River base, {base}, Queenstown", self_drive_minutes_before=int(early),
                shuttle=f"Station Building, {shuttle}, Queenstown. Complimentary for selected departures.",
                shuttle_minutes_before=int(lead))


def table(page, kind):
    opening, body = one(r'(<table class="' + kind + r'"[^>]*>)(.*?)</table>', page)
    require(not HIDDEN.search(unescape(opening)))
    # Include the parent group's attributes in each row's visibility check.
    rows = []
    group = ""
    for token in re.split(r"(<tbody\b[^>]*>|</tbody>|<tr\b.*?</tr>)", body, flags=re.S | re.I):
        if not token.strip():
            continue
        if token.lower().startswith("<tbody"):
            require(not group)
            group = token
        elif token.lower() == "</tbody>":
            require(group)
            group = ""
        else:
            require(token.lower().startswith("<tr") and token.lower().endswith("</tr>"))
            rows.append(group + token)
    require(not group and rows and len(rows) == body.lower().count("<tr") == body.lower().count("</tr>"))
    return rows


def pair(row):
    cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
    require(row.count("<td") == 2 and len(cells) == 2 and "<th" not in row)
    return [clean(c) for c in cells]


def schedule(page, lead):
    rows = table(page, "details half")
    require(not any(HIDDEN.search(unescape(row)) for row in rows))
    require(not HIDDEN.search(one(r"(<h4\b[^>]*>Trip Details</h4>\s*<table [^>]+>(?:\s*<tbody[^>]*>)?)", page)))
    values = dict(pair(row) for row in rows)
    require(len(values) == len(rows) == 6 and values.get("Days") == "7 Days"
            and values.get("Check-in") == f"{lead}min prior")
    clock = r"(?:[1-9]|1[012])(?:[.:][0-5]\d)?[ap]m"
    for label, pattern in (("Opening Hours", clock + " - " + clock), ("First / Last Trip", clock + " / " + clock),
                           ("Trip Length", r"\d+mins"), ("Departures", r"Every \d+ minutes")):
        require(re.fullmatch(pattern, values.get(label, "")))
    return {k: v for k, v in values.items() if k not in ("Days", "Check-in")}


def prices(key, page, today, ages, skipped):
    expected = ["Adult", "Child"] if key == "individual" else [f"2 Adults, 2 Children ({ages}yrs)"]
    result = dict(pass_type=key, source_url=PASSES[key], prices_nzd={}, valid_through=None)
    try:
        require(page.count("<table") == 2)
        title, valid = one(r"(<h3\b[^>]*>Pricing:</h3>)\s*<table\b.*?</table>\s*(<p\b[^>]*>.*?</p>)", page)
        require(not HIDDEN.search(unescape(title + valid)))
        date = one(r"^Prices are valid for travel up to (\d+ \w+ \d{4}) only\.$", clean(valid))
        end = datetime.strptime(date, "%d %B %Y").date()
        result["valid_through"] = end.isoformat()
        rows = table(page, "half")
    except ValueError:
        skipped.append(key + " table or validity")
        return result
    if end < today:
        skipped.append(key + " expired prices")
        return result
    seen = set()
    for i, row in enumerate(rows, 1):
        label = ""
        try:
            label, amount = pair(row)
            require(label in expected)
            if label in seen:
                result["prices_nzd"].pop(label, None)
                skipped.append(f"{key} duplicate {label}, all occurrences")
                continue
            seen.add(label)
            require(not HIDDEN.search(unescape(row)) and re.fullmatch(r"\$[1-9]\d*(?:\.\d\d)?", amount))
            result["prices_nzd"][label] = amount[1:]
        except ValueError:
            skipped.append(f"{key} row {i} ({label if label in expected else 'unknown'})")
    skipped.extend(f"{key} missing {k}" for k in expected if k not in seen)
    return result


def lookup(args):
    source = PASSES["individual"]
    if args not in ([], ["--json"]):
        return error_envelope(2, "Expected only optional --json", provenance(source, OWNER))
    skipped, results, times = [], [], []
    try:
        source = TERMS
        terms = paragraphs(fetch(source))
        require("charged in New Zealand Dollars unless you select an alternative currency." in terms
                and "Failure to check in on time may result in your seat being forfeited with no refund." in terms)
        source = FAQ
        rules = conditions(fetch(source))
        today = datetime.now(NZ).date()
        for key, source in PASSES.items():
            page = fetch(source)
            results.append(prices(key, page, today, rules["child_ages"], skipped))
            try:
                times.append(schedule(page, rules["self_drive_minutes_before"]))
            except ValueError:
                skipped.append(key + " trip details")
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(source, OWNER), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Cannot verify source, terms or FAQ including check-in times and locations", provenance(source, OWNER))
    if len(times) == 2 and times[0] != times[1]:
        skipped.append("Trip details disagree")
        times = []
    meta = provenance(PASSES["individual"], OWNER)
    meta.update(terms_url=TERMS, faq_url=FAQ, timezone="Pacific/Auckland", currency="NZD",
                conditions=rules, ordinary_trip_details=times[0] if times else None,
                total=len(PASSES), returned=len(results), prices_returned=sum(len(r["prices_nzd"]) for r in results),
                paging_complete=True, partial=bool(skipped), skipped=skipped,
                limits="Prices valid for travel through the dates shown. Online NZD unless another currency selected. "
                       "Schedule and FAQ undated. Actual departures, seats, daily height threshold and final charges unknown.")
    return result_envelope(results, meta)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args in (["-h"], ["--help"]):
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--json", action="store_true")
        parser.print_help()
        return 0
    data = lookup(args)
    m = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(m["source_url"], data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, "| Pacific/Auckland | retrieved", m["retrieved_at"])
        print(FAQ, TERMS, m["limits"], sep="\n")
        if m["partial"]:
            print("Partial. Unknown or skipped", ", ".join(m["skipped"]))
        for block in (m["conditions"], m["ordinary_trip_details"] or {}):
            for key, value in block.items():
                print(key.replace("_", " "), value, sep=" | ")
        print(m["returned"], "passes,", m["prices_returned"], "fare rows, no paging")
        for row in data["results"]:
            print(row["source_url"], "valid through", row["valid_through"] or "unknown")
            if not row["prices_nzd"]:
                print("Published fare unknown or expired")
            for label, value in row["prices_nzd"].items():
                print(label, "NZD", value)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
