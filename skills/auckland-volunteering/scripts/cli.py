#!/usr/bin/env python3
"""Read one search page from Volunteering Auckland."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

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
NOTE = "Listing dates and current vacancies unknown. Event dates are NZ calendar dates."


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--category", help=", ".join(CATEGORIES.values()))
    parser.add_argument("--type", help=", ".join(TYPES.values()))
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    params = {}
    for arg, key, labels in ((args.category, "cat", CATEGORIES), (args.type, "type", TYPES)):
        if arg is not None:
            code = next((k for k, v in labels.items() if v.casefold() == arg.strip().casefold()), None)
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
    link, role_id, title = one(r'<h3><a href="(' + re.escape(URL) + r'/(\d+)/[^"/?#]+)">([^<]+)</a></h3>',
                               card, "role link")
    details = one(r'<div class="meta">(.*?)</div>', card, "role information")
    org, category, label, hours, schedule, place, dates = one(
        r'<a href="' + re.escape(BASE) + r'/orgs/[^"]+">([^<]+)</a>\s*<br>\s*'
        r'<a href="' + re.escape(URL) + r'\?cat=(\d+)">([^<]+)</a>\s*\|\s*'
        r'<a href="' + re.escape(URL) + r'\?hours=(\d+)">([^<]+)</a>\s*\|\s*([^<]*)<br>([^<]*)\Z',
        details, "role details")
    if (CATEGORIES.get(int(category)) != clean(label) or HOURS.get(int(hours)) != clean(schedule)
            or ("cat" in params and params["cat"] != int(category)) or not clean(title) or not clean(org)):
        raise ValueError("Unexpected category, hours, title or organisation")
    return dict(id=role_id, title=clean(title), organisation=clean(org), url=link, category=clean(label),
                hours=clean(schedule), area=clean(place) or None, **event(clean(dates), today))


def parse(body, params, meta):
    if "</html>" not in body or "\ufffd" in body:
        raise ValueError("Incomplete volunteer roles page")
    for field, labels in (("cat", CATEGORIES), ("type", TYPES)):
        options = one(r'<select class="form-control" name="' + field + r'">(.*?)</select>', body, field)
        selected, label = one(r'<option value="(\d*)" selected="selected">([^<]+)</option>', options, field)
        if (selected != str(params.get(field, "")) or
                (field in params and clean(label) != labels[params[field]])):
            raise ValueError("Search filters changed")
    if "<h4>No roles available</h4>" in body:
        raise InvalidInput("No listings on this page. Current vacancies unknown.")
    cards = body.split('<div class="row list">')[1:]
    if not 1 <= len(cards) <= 10 or len(cards) != body.count('<p class="excerpt">'):
        raise ValueError("Missing or incomplete role cards")
    page = params["page"]
    pages = 1
    if 'class="pagination' in body:
        pager = one(r'<ul class="pagination flex-wrap" role="navigation">(.*?)</ul>', body, "page links")
        current = one(r'aria-current="page"><span class="page-link">(\d+)</span>', pager, "current page")
        numbers = re.findall(r'class="page-link" href="[^"]+">(\d+)</a>', pager)
        if int(current) != page or not numbers:
            raise ValueError("Wrong result page")
        pages = max([page, *map(int, numbers)])
    more = page < pages
    if (page > pages or more != ('rel="next"' in body) or (more and len(cards) != 10)
            or (pages == 1 and len(cards) == 10)):
        raise ValueError("Incomplete or ambiguous pagination")
    today = datetime.now(NZ).date()
    rows = [role(card, params, today) for card in cards]
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Repeated role")
    meta.update(page=page, pages=pages, returned=len(rows), paging_complete=not more,
                next_page=page + 1 if more else None, total=None if more else (page - 1) * 10 + len(rows),
                category=CATEGORIES.get(params.get("cat")), role_type=TYPES.get(params.get("type")), note=NOTE)
    return result_envelope(rows, meta)


def run(argv):
    meta = provenance(URL, "Volunteering Auckland", licence="All rights reserved")
    try:
        params = arguments(argv)
        meta["source_url"] += "?" + urlencode(params)
        body = nzfetch.fetch_text(meta["source_url"], timeout=14, allowed_hosts={HOST}, max_bytes=500_000)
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
        print(f"Page {m['page']}/{m['pages']} • {m['returned']} of {m['total'] or 'unknown'} • {NOTE}")
        for r in result["results"]:
            print(f"\n{r['title']} • {r['organisation']}")
            print(f"{r['category']} • {r['hours']} • {r['area'] or 'Area unknown'}")
            if r["listed_dates"]:
                print(r["listed_dates"], r.get("warning", ""))
            print(r["url"])
        if m["next_page"]:
            print(f"Next page: --page {m['next_page']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
