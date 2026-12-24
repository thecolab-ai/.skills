#!/usr/bin/env python3
"""Look up Thames-Coromandel transfer stations and dated timetable changes."""
from datetime import datetime, timedelta
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Thames-Coromandel District Council"
HOST = "www.tcdc.govt.nz"
CREDIT = "© Thames-Coromandel District Council and related parties. Lawful personal non-commercial viewing only."
PANEL = '<div class="oc-wysiwyg-container-panel">'
CONTENT = '<div class="oc-wysiwyg-container-panel-content">'
BASE = f"https://{HOST}/Our-Services/Rubbish-and-Recycling/Refuse-and-recycling-transfer-Stations-RTS/"
SUFFIX = "-refuse-and-recycling-transfer-stations"
HOURS = BASE + "Hours-at" + SUFFIX
LOCATIONS = BASE + "Locations-of" + SUFFIX
FEES = BASE + "Fees-and-charges-at" + SUFFIX
NOTICE = ("Scheduled local hours only. Live access and publication dates unknown. "
          "Summer and holiday exceptions apply. Unlisted after-hours access is unknown.")
WITHDRAWN = re.compile(r"<(?:s|strike|del|template)\b|line-through|display\s*:\s*none|\bhidden\b", re.I)
CLOCK = r"(?:1[0-2]|[1-9])(?:\.[0-5]\d)?[ap]m"
SPAN = CLOCK + "–" + CLOCK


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


def fold(s):
    return plain(s)


def text(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", s)).split())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fetch(url):
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=1000000, same_page=True)
    require(page.count("</html>") == 1, "Truncated listing")
    require(not re.search(r"""rel\s*=\s*['"]?next""", page, re.I), "Paged listing")
    # District-wide alerts above the heading carry their own "See more" links.
    empty_page.no_next_page(page[page.index("<h1"):])
    body, = re.findall(r"<!--normalTemplateStart-->(.*?)<!--normalTemplateEnd-->", page, re.S)
    body = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", body, flags=re.I | re.S)
    h1, body = body.split("</h1>")
    require(text(h1) == url.split("/")[-1].replace("-", " ") and not WITHDRAWN.search(h1),
            "Unverified station page")
    return body


def towns(value):
    names = re.split(", | and ", value)
    require(len(names) == len(set(names)) and all(names), "Repeated or blank station")
    return set(names)


def locations(body):
    intro, *panels = body.split(PANEL)
    listed, = re.findall(r"\(RTS\) – at ([^.]+)\.", text(intro))
    sites = towns(listed)
    require(not WITHDRAWN.search(intro) and len(panels) == len(sites) == body.count(CONTENT),
            "Location panels disagree with district list")
    addresses, skipped = {}, []
    for pos, panel in enumerate(panels, 1):
        try:
            title, detail = panel.split(CONTENT)
            name, = re.findall(r"<h2>(.*?)</h2>", title, re.S)
            name = text(name)
            paragraphs = [text(p) for p in re.findall(r"<p>(.*?)</p>", detail, re.S) if text(p)]
            label, address, *extra = paragraphs
            if pos == len(panels) and extra and extra[-1] == "Check out their hours here.":
                extra.pop()
            require(not extra or (len(extra) == 1 and re.fullmatch(r"Phone: [0-9 ]+", extra[0])),
                    "Additional station information")
            covered = "".join(paragraphs)
            require(text(title) == name and covered.replace(" ", "") == text(detail).replace(" ", ""),
                    "Unverified station notice")
            require(name in sites and label == name + " Refuse and Recycling Transfer Station"
                    and not WITHDRAWN.search(panel) and "\ufffd" not in panel
                    and re.fullmatch(r"\d+[A-Z]? .+, " + re.escape(name), address),
                    "Unverified station or street address")
        except ValueError:
            skipped.append(f"Location panel {pos}")
            continue
        require(name not in addresses, "Conflicting station addresses")
        addresses[name] = address
    require(addresses, "No readable addresses")
    notice = text(re.sub(r"</(?:p|h[1-6]|div|li)>|<br\s*/?>", " ", intro, flags=re.I))
    require("\ufffd" not in notice, "Damaged location notice")
    return sites, addresses, skipped, notice


def lines(body):
    require(not WITHDRAWN.search(body) and "\ufffd" not in body, "Hidden or damaged council text")
    blocks = re.findall(r"<(p|li|h3)\b[^>]*>(.*?)</\1>", body, re.S)
    values = [text(part) for _, part in blocks if text(part)]
    require("".join(values).replace(" ", "") == text(body).replace(" ", ""),
            "Unaccounted schedule or payment text")
    return values


def charges(body, sites):
    payment, weigh, link = lines(body)
    require("don't take cash for payment, but welcome EFTPOS, debit and credit cards." in payment
            and link == "Check out the fees and charges", "Unverified payment policy")
    (yes, no), = re.findall(r"Please note: The following RTS sites have weighbridges: (.+)[.] "
                       r"These sites have no weighbridges: (.+)[.]$", weigh)
    positive, negative = towns(yes), towns(no)
    require(positive | negative == sites and not positive & negative, "Conflicting weighbridge lists")
    return payment, positive


def date(s):
    stamp = datetime.strptime(s, "%A %d %B %Y").date()
    require(stamp.strftime("%A") == s.split()[0], "Conflicting weekday")
    return stamp


def clock_time(value):
    fmt = "%I.%M%p" if "." in value else "%I%p"
    return datetime.strptime(value, fmt).time()


def hours(body, sites, meta):
    (summer, large, daily, during, outside, small, days, standard, extended, season,
     holidays, closed, christmas, newyear, friday, anzac, cutoff, last,
     after, names, bags, glass, rest) = lines(body)
    require(holidays == "Public holiday closures" and closed == "All transfer stations are closed on:"
            and [christmas, newyear, friday] == ["Christmas Day", "New Year's Day", "Good Friday"]
            and re.fullmatch(rf"Anzac Day: Closed until ({CLOCK}), then open \1–{CLOCK}", anzac)
            and cutoff == "Last transaction"
            and re.search(r"The last customer transaction is [1-9]\d? minutes before closing\.", last),
            "Missing holiday or cutoff conditions")
    require(daily == days == "Seven days a week" and re.fullmatch("During daylight saving: " + SPAN, during)
            and re.fullmatch("Outside daylight saving: " + SPAN, outside)
            and re.fullmatch("Standard hours: " + SPAN, standard)
            and re.fullmatch("Summer extended hours: " + SPAN + r" for approximately \d+ weeks each year", extended),
            "Incomplete regular hours")
    for line in (summer, during, outside, standard, extended, anzac):
        (opening, closing), = re.findall(rf"({CLOCK})(?:–| to )({CLOCK})", line)
        require(clock_time(opening) < clock_time(closing), "Inverted or empty opening period")
    first, start = large.split(" opening hours from ")
    second, other = small.split(" opening hours from ")
    a, b = towns(first), towns(second)
    require(a | b == sites and not a & b and start == other, "Inconsistent coverage or change dates")
    change = date(start)
    (start_day, last_day), = re.findall(
        rf"summer hours of {CLOCK} to {CLOCK}, seven days a week, from (\w+ \d+ \w+) until (\w+ \d+ \w+ \d{{4}}), "
        r"except for closures on Christmas Day and New Year’s Day\.", summer)
    end = date(last_day)
    begin = date(start_day + f" {end.year-1}")
    require(summer.startswith("Summer hours:All ") and begin < end and end + timedelta(days=1) == change
            and season == f"{begin.year}/{end.year%100:02d} summer: {begin:%d %B}–{end:%d %B}"
            and -180 <= (nztime.now().date() - change).days <= 180, "Stale or inconsistent season")
    require(after == "After-hours drop-off" and names.endswith(" have after-hours facilities for:")
            and bags == "household rubbish bags: check for charges" and glass == "household recycling and glass: free"
            and "all other waste and recycling" in rest and "normal opening hours" in rest,
            "Unverified after-hours terms")
    late = towns(names.removesuffix(" have after-hours facilities for:"))
    require(late <= sites, "Unknown after-hours location")
    meta.update(latest_data=change.isoformat(), date_basis="regular schedule effective from",
                summer=summer, holiday_closures=[closed, christmas, newyear, friday, anzac],
                cutoff=last, after_hours=[names, bags, glass, rest])
    return {s: [large, daily, during, outside] if s in a else [small, days, standard, extended, season]
            for s in sites}, late


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--station", type=fold, help="exact town name, macrons optional")
    parser.add_argument("--json", action="store_true")
    url = HOURS
    try:
        args = parser.parse_args(argv)
        if args.station == "":
            raise Invalid("Supply a station name or omit --station")
        meta = {}
        url = LOCATIONS
        sites, addresses, skipped, meta["location_intro"] = locations(fetch(url))
        if args.station and args.station not in {fold(n) for n in sites}:
            raise Invalid("Unknown station. Choose " + ", ".join(sorted(sites)))
        url = HOURS
        schedules, late = hours(fetch(url), sites, meta)
        url = FEES
        payment, scales = charges(fetch(url), sites)
        rows = [dict(station=name, address=address, regular_schedule=schedules[name],
                     after_hours_listed=name in late, weighbridge=name in scales)
                for name, address in addresses.items() if not args.station or args.station == fold(name)]
        if not rows:
            url = LOCATIONS
            raise ValueError(f"No verified address. Skipped {skipped}")
        meta.update(provenance(HOURS, OWNER, licence=CREDIT))
        meta.update(total=len(sites), returned=len(rows), paging_complete=True, partial=bool(skipped),
                    skipped=skipped, locations_url=LOCATIONS, payment_url=FEES, payment=payment,
                    timezone="Pacific/Auckland", notice=NOTICE)
        return result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        message = f"Cannot verify transfer stations. {exc}"
        if isinstance(exc, Invalid):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
            message = f"Network error. {exc}"
        return error_envelope(code, message, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(CREDIT, HOURS, LOCATIONS, FEES, sep="\n")
        print("{returned} of {total} | Pacific/Auckland | {date_basis} {latest_data} | retrieved {retrieved_at}".format(**m))
        print(NOTICE, m["location_intro"], m["payment"], m["summer"], *m["holiday_closures"], m["cutoff"], *m["after_hours"], sep="\n")
        if m["partial"]:
            print("Partial. Skipped", *m["skipped"])
        for r in data["results"]:
            print(r["station"], r["address"], "weighbridge", r["weighbridge"],
                  "after-hours listed", r["after_hours_listed"], sep=" | ")
            print(*r["regular_schedule"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
