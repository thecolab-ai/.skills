#!/usr/bin/env python3
"""Read one search page from Volunteering Auckland."""
import html, re, unicodedata
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

# The rel attribute can contain several space-separated tokens in any order.
NEXT_REL = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])"""
HOST = "volunteeringauckland.org.nz"
BASE = f"https://{HOST}"
URL = BASE + "/roles"
CATEGORIES = {
    1: "Administration", 3: "Animal Care", 4: "Arts & Crafts", 20: "Business Support",
    7: "Committee & Board", 5: "Companionship", 14: "Conservation", 10: "Driving", 11: "Events",
    6: "Food Services", 13: "Fundraising", 31: "Gardening", 15: "Health & Medical", 16: "Hosting",
    8: "Information & Advice", 17: "IT", 28: "Languages", 18: "Management", 21: "Marketing & Communications",
    32: "Mentoring", 19: "Practical Help", 34: "Promotion", 23: "Research", 24: "Retail",
    33: "Social Support", 25: "Sports", 27: "Trades & Maintenance", 29: "Tutoring", 30: "Youth & Children",
}
TYPES = {1: "Ongoing", 2: "Event", 3: "One-off", 4: "Project"}
HOURS = {1: "Working Hours", 2: "Evenings/Weekends", 3: "Both/Flexible"}
HOUR_FILTERS = {**HOURS, 3: "Any Hours"}
NOTE = "Listing dates and current vacancies unknown. Event dates are NZ calendar dates."


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--category", help=", ".join(CATEGORIES.values()))
    parser.add_argument("--type", help=", ".join(TYPES.values()))
    parser.add_argument("--hours", help=", ".join(HOUR_FILTERS.values()) + ". Both time filters include flexible roles.")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    params = {}
    for arg, key, labels in ((args.category, "cat", CATEGORIES), (args.type, "type", TYPES),
                             (args.hours, "hours", HOUR_FILTERS)):
        if arg is not None:
            code = next((k for k, v in labels.items() if plain(v) == plain(arg)), None)
            if code is None:
                parser.error(f"Unknown {key}. Choose from " + ", ".join(labels.values()))
            params[key] = code
    if not 1 <= args.page <= 999:
        parser.error("Use a page from 1 to 999")
    return dict(params, page=args.page)


def clean(s):
    return " ".join(html.unescape(s).split())


def one(pattern, source, field):
    matches = re.findall(pattern, source, re.S)
    if len(matches) != 1:
        raise ValueError(f"Missing or changed {field}")
    return matches[0]


def event(label, today):
    result = {"listed_dates": label or None, "start": None, "end": None}
    if not label:
        return result
    try:
        dates = [datetime.strptime(s, "%d %B %Y").date() for s in label.split(" to ")]
        if len(dates) > 2 or dates[0] > dates[-1] or dates[0].year < 2000:
            raise ValueError
    except ValueError:
        result["warning"] = "Source dates invalid or inconsistent. Event dates unknown."
        return result
    result.update(start=dates[0].isoformat(), end=dates[-1].isoformat())
    if dates[-1] < today:
        result["warning"] = "Listed event date has passed."
    return result


def role(card, params, today):
    if card.count('<p class="excerpt">') != 1 or "\ufffd" in card:
        raise ValueError("Incomplete card")
    link, role_id, title = one(r'<h3><a href="(' + re.escape(URL) + r'/(\d+)/[^"/?#]+)">([^<]+)</a></h3>',
                               card, "role link")
    details = one(r'<div class="meta">(.*?)</div>', card, "role information")
    org, category, label, hours, schedule, place, dates = one(
        r'<a href="' + re.escape(BASE) + r'/orgs/[^"]+">([^<]+)</a>\s*<br>\s*'
        r'<a href="' + re.escape(URL) + r'\?cat=(\d+)">([^<]+)</a>\s*\|\s*'
        r'<a href="' + re.escape(URL) + r'\?hours=(\d+)">([^<]*)</a>\s*\|\s*([^<]*)<br>([^<]*)\Z',
        details, "role details")
    if (CATEGORIES.get(int(category)) != clean(label) or (clean(schedule) and HOURS.get(int(hours)) != clean(schedule))
            or ("cat" in params and params["cat"] != int(category)) or not clean(title) or not clean(org)):
        raise ValueError("Unexpected category, hours, title or organisation")
    timing = event(clean(dates), today)
    if params.get("hours") in (1, 2) and int(hours) not in (params["hours"], 3):
        raise ValueError("Hours outside requested filter")
    if not clean(schedule):
        timing["warning"] = (timing.get("warning", "") + " Hours unknown.").strip()
    return dict(id=role_id, title=clean(title), organisation=clean(org), url=link, category=clean(label),
                hours=clean(schedule) or None, area=clean(place) or None, **timing)


def page_numbers(pager, params):
    page = params["page"]
    numbers = []
    anchors = re.findall(r'<a class="page-link" href="([^"]+)"([^>]*)>([^<]+)</a>', pager)
    if len(anchors) != len(re.findall(r"<a\b", pager, re.I)):
        raise ValueError("Unrecognised page link")
    for href, attrs, label in anchors:
        if 'rel="prev"' in attrs:
            number = page - 1
        elif 'rel="next"' in attrs:
            number = page + 1
        else:
            number = int(label)
            numbers.append(number)
        target = urlsplit(html.unescape(href))
        expected = sorted((key, str(value)) for key, value in dict(params, page=number).items())
        if (number < 1 or target.scheme != "https" or target.netloc != HOST or target.path != "/roles"
                or sorted(parse_qsl(target.query, keep_blank_values=True)) != expected):
            raise ValueError("Page link changes page number or search filters")
    if not numbers:
        raise ValueError("Missing page numbers")
    return numbers


def filter_options(body, field):
    options = one(r'<select class="form-control" name="' + field + r'">(.*?)</select>', body, field)
    if len(re.findall(r"<option\b[^>]*\sselected(?=[\s=>/])", options, re.I)) > 1:
        raise ValueError(f"Conflicting {field} options")
    return options


def parse(body, params, meta):
    body = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", body, flags=re.I | re.S)
    headings = re.findall(r"<(title|h1)\b[^>]*>(.*?)(?:</\1>|\Z)", body, re.I | re.S)
    if (any(re.search(r"\b(?:service unavailable|temporarily unavailable|under maintenance)\b",
                      plain(re.sub(r"<[^>]*>", " ", heading))) for _, heading in headings)
            or re.search(r"<meta\b[^>]*http-equiv\s*=\s*['\"]?refresh\b", body, re.I)):
        raise ValueError("Source unavailable or redirecting")
    if body.count("</html>") != 1:
        raise ValueError("Incomplete volunteer roles page")
    for field, labels in (("cat", CATEGORIES), ("type", TYPES)):
        options = filter_options(body, field)
        selected, label = one(r'<option value="(\d*)" selected="selected">([^<]+)</option>', options, field)
        if (selected != str(params.get(field, "")) or
                (field in params and clean(label) != labels[params[field]])):
            raise ValueError("Search filters changed")
    if "hours" in params or 'name="hours"' in body:
        options = filter_options(body, "hours")
        selected = re.findall(r'<option value="(\d+)" selected="selected">([^<]+)</option>', options)
        # Without a filter the first option (Any Hours) is the default.
        hours = params.get("hours", 3)
        if not selected and "hours" not in params:
            if "selected" in options.lower() or not options.strip().startswith('<option value="3">Any Hours</option>'):
                raise ValueError("Unknown default hours")
        elif selected != [(str(hours), HOUR_FILTERS[hours])]:
            raise ValueError("Hours filter changed")
    meta["hours"] = HOUR_FILTERS.get(params.get("hours"))
    heading = CATEGORIES.get(params.get("cat"), "All") + " Volunteer Roles:"
    if clean(one(r"<h3>([^<]*Volunteer Roles:)</h3>", body, "listing heading")) != heading:
        raise ValueError("Wrong category heading")
    page = params["page"]
    pager = None
    if 'class="pagination' in body:
        pager = one(r'(<ul class="pagination flex-wrap" role="navigation">.*?</ul>)', body, "page links")
        numbers = page_numbers(pager, params)
    if "<h4>No roles available</h4>" in body:
        if pager:
            if (max(numbers) >= page or 'aria-current="page"' in pager or 'rel="prev"' not in pager
                    or 'aria-disabled="true" aria-label="Next &raquo;"' not in pager or 'rel="next"' in pager):
                raise ValueError("Conflicting page links on empty page")
            body = body.replace(pager, "", 1)
        title, = re.findall(r'<div class="col-md-8 content-main">\s*<h3>([^<]+)</h3>\s*'
                            r'<div class="message">\s*<h4>No roles available</h4>\s*'
                            r'<p>Please try again later or subscribe to our newsletter to be informed about new roles\.</p>'
                            r'\s*</div>\s*</div>', body)
        if ("\ufffd" in body or clean(title) != heading or re.search(
                r"""row list|excerpt|pagination|""" + NEXT_REL + r"""|unavailable|unable to load|under maintenance|/roles/\d+""",
                body, re.I)):
            raise ValueError("Conflicting vacancy listing")
        if params["page"] > 1:
            raise InvalidInput("Page outside results")
        meta.update(page=1, pages=1, returned=0, total=0, next_page=None, paging_complete=True,
                    category=CATEGORIES.get(params.get("cat")), role_type=TYPES.get(params.get("type")),
                    partial=False, skipped_count=0, skipped=[], note=NOTE,
                    warning="None listed. Current vacancies unknown.")
        return result_envelope([], meta)
    cards = body.split('<div class="row list">')[1:]
    if not 1 <= len(cards) <= 10 or body.count('<p class="excerpt">') > len(cards):
        raise ValueError("Missing or incomplete role cards")
    pages = 1
    if pager:
        current = one(r'aria-current="page"><span class="page-link">(\d+)</span>', pager, "current page")
        if int(current) != page:
            raise ValueError("Wrong result page")
        pages = max(page, *numbers)
    more = page < pages
    next_links = re.findall(NEXT_REL, body, re.I)
    if (page > pages or len(next_links) != int(more)
            or (more and (len(cards) != 10 or 'rel="next"' not in pager))):
        raise ValueError("Incomplete or ambiguous pagination")
    today = datetime.now(NZ).date()
    rows, skipped, seen = [], [], set()
    for i, card in enumerate(cards, 1):
        try:
            row = role(card, params, today)
            if row["id"] in seen:
                raise ValueError("Repeated role")
        except ValueError as exc:
            named = re.search(r'<h3><a [^>]+>([^<]+)</a>', card)
            name = " " + clean(named[1]) if named else ""
            skipped.append(f"card {i}{name} ({exc})")
            continue
        seen.add(row["id"])
        rows.append(row)
    if not rows:
        raise ValueError("No readable roles")
    meta.update(partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                warning=f"Skipped {len(skipped)}: " + ", ".join(skipped) if skipped else "")
    meta.update(page=page, pages=pages, returned=len(rows), paging_complete=not more,
                next_page=page + 1 if more else None, total=None if more else (page - 1) * 10 + len(cards),
                category=CATEGORIES.get(params.get("cat")), role_type=TYPES.get(params.get("type")), note=NOTE)
    return result_envelope(rows, meta)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.port not in (None, 443) or actual.username is not None
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) !=
               sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Source redirected to a different page or query")
    return body.decode("utf-8", "replace")


def run(argv):
    meta = provenance(URL, "Volunteering Auckland", licence="All rights reserved")
    try:
        params = arguments(argv)
        meta["source_url"] += "?" + urlencode(params)
        body = fetch_text(meta["source_url"], timeout=14, allowed_hosts={HOST}, max_bytes=500_000)
        return parse(body, params, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        m = result["meta"]
        print(f"{m['publisher']} • {m['source_url']} • retrieved {m['retrieved_at']}")
        print(f"Page {m['page']}/{m['pages']} • {m['returned']} of {m['total'] if m['total'] is not None else 'unknown'} • {NOTE}")
        if m["hours"]:
            print(f"Hours filter: {m['hours']} (includes flexible roles)")
        if m["warning"]:
            print(m["warning"])
        for r in result["results"]:
            print(f"\n{r['title']} • {r['organisation']}")
            print(f"{r['category']} • {r['hours'] or 'Hours unknown'} • {r['area'] or 'Area unknown'}")
            if r["listed_dates"]:
                print(r["listed_dates"], r.get("warning", ""))
            print(r["url"])
        if m["next_page"]:
            print(f"Next page: --page {m['next_page']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
