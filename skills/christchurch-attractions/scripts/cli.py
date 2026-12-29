#!/usr/bin/env python3
"""Read single-attraction price labels and seasonal hours from Christchurch Attractions."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Christchurch Attractions (The Wood Scenic Line Limited)"
HOST = "www.christchurchattractions.nz"
BASE = f"https://{HOST}/"
PAGES = {
    "tram": ("christchurch-tram", "Christchurch Tram"),
    "gondola": ("christchurch-gondola", "Christchurch Gondola"),
    "punting": ("punting", "Punting on the Avon"),
    "gardens": ("botanic-gardens-tour", "Christchurch Botanic Gardens Tour"),
}
WARNING = ("Price effective dates unknown. Seasonal labels give no year. Preserve Christmas exceptions. "
           "Actual operation, availability and final prices unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def prices(block):
    lines, terms = re.findall(r"<p\b[^>]*>(.*?)</p>", block, re.S)
    values = [clean(s) for s in re.split(r"<br\s*/?>", lines) if clean(s)]
    terms = clean(terms)
    if (len(values) != 4 or block.count("<p>") != 2 or not terms.startswith("*Child age")
            or "years" not in terms or "family" not in terms or "children" not in terms):
        raise ValueError("Missing pricing or age and family terms")
    rows = []
    for group, line in zip(("Adult", "Child*", "Infant", "Family*"), values):
        name, amount = (s.strip() for s in line.split(":"))
        if name != group or not re.fullmatch(r"NZ\$\d+(?:\.\d{2})?|Free", amount):
            raise ValueError("Changed ticket group or amount")
        rows.append(dict(ticket=name, listed_price=amount))
    return rows, terms


def details(block, key):
    lines = [clean(s) for s in re.findall(r'<div class="vcex-list-item-text[^"]*">(.*?)</div>', block, re.S)]
    end, = [i for i, line in enumerate(lines) if line.startswith("NO MINIMUM AGE:")]
    duration, *hours, age = lines[:end + 1]
    if (not duration.startswith("DURATION:") or not re.search(r"\d", duration)
            or "accompanied" not in age or "adult" not in age or not all(hours)):
        raise ValueError("Missing duration or age condition")
    if key == "gondola":
        if not hours[-1].startswith("PHONE:"):
            raise ValueError("Unexpected gondola details")
        hours.pop()
    if key in ("gondola", "tram"):
        if hours.pop(0) != "HOURS:":
            raise ValueError("Changed hours heading")
    if any(not re.search(r"\d", line) for line in hours):
        raise ValueError("Missing hour details")
    if len(hours) != {"tram": 5, "gondola": 6, "gardens": 1, "punting": 2}[key]:
        raise ValueError("Missing or extra hour lines")
    required = {
        "tram": ("Last tram", "stop 1", "Dec-Feb", "May-Sep", "Oct-Nov"),
        "gondola": ("Last ride down", "May-Sep", "Oct-Nov", "1-24 Dec", "26 Dec"),
        "gardens": ("Oct-Apr", "May-Sep", "Bookings", "closed"),
        "punting": ("ANTIGUA BOAT SHEDS", "WORCESTER BRIDGE", "Nov-Mar", "Oct-Apr", "May-Sep"),
    }
    if not all(s in " ".join(hours) for s in ("25 Dec", "Christmas Day", *required[key])):
        raise ValueError("Missing holiday or seasonal hours")
    paragraphs = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", block, re.S)]
    extra = []
    warning = WARNING
    if key == "tram":
        # The operator publishes this paragraph only around Christmas.
        exceptions = [p for p in paragraphs if "final tram" in p]
        if len(exceptions) > 1 or any(not p.startswith("Christmas Day") or not re.search(r"\d", p) for p in exceptions):
            raise ValueError("Changed Christmas final departure")
        terms, = [p for p in paragraphs if p.startswith("Child age is") and "supervise" in p]
        extra = [*exceptions, terms.split("As in any city street")[0].strip()]
        warning += (" The separate Christmas final departure differs from the general last tram rule." if exceptions
                    else " The page lists no separate Christmas final departure; confirm it with the operator.")
    if key == "punting":
        antigua, = [p.split("This site is open ")[-1] for p in paragraphs
                    if p.startswith("Our Antigua Boat Sheds site") and "This site is open " in p]
        worcester, = [p.split("Our Worcester Bridge site will ")[-1] for p in paragraphs
                      if p.startswith("Our Worcester Bridge site") and "Our Worcester Bridge site will " in p]
        if "winter" not in antigua or "summer" not in antigua or "cruise ship" not in worcester:
            raise ValueError("Incomplete punting seasonal notes")
        check_in, = [p for p in paragraphs if p.startswith("Guests must arrive") and "bookings are essential" in p]
        extra = ["Antigua Boat Sheds: " + antigua, "Worcester Bridge: " + worcester, check_in]
        warning += (" Antigua's season ranges disagree between Quick Info and the site description. "
                    "Keep both. Day-specific hours unknown. Worcester has additional limited opening dates.")
    return dict(duration=duration, hours=hours, age=age, additional_notes=extra, warning=warning)


def lookup(key):
    path, name = PAGES[key]
    url = BASE + path + "/"
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000, same_page=True)
    if ("</html>" not in page or "\ufffd" in page
            or not clean(re.findall(r"<title>(.*?)</title>", page)[0]).startswith(name + " –")):
        raise ValueError("Wrong or incomplete activity page")
    empty_page.whole_list(page)
    modified, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    if datetime.fromisoformat(modified.replace("Z", "+00:00")).tzinfo is None:
        raise ValueError("Missing timezone on page revision")
    _, rest = page.split(">Pricing</span>")
    block, info = rest.split(">Quick Info</span>")
    rows, terms = prices(block)
    meta = provenance(url, OWNER, licence="© The Wood Scenic Line Limited. All rights reserved.")
    meta.update(details(info, key), attraction=name, ticket_terms=terms, total=len(rows), returned=len(rows),
                page_modified=modified, currency="NZD", timezone="Pacific/Auckland", paging_complete=True)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("attraction", choices=PAGES)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        url = BASE + PAGES[args.attraction][0] + "/"
        data = lookup(args.attraction)
    except (ValueError, KeyError, IndexError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        data = error_envelope(code, f"Prices and hours unknown. {exc}", provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(url, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, url, "retrieved", meta["retrieved_at"])
        print(meta["attraction"], meta["total"], "ticket groups | one page complete | NZD | Pacific/Auckland")
        print("Page revised", meta["page_modified"])
        print(meta["warning"])
        for row in data["results"]:
            print(row["ticket"], row["listed_price"])
        print(meta["ticket_terms"], meta["age"], meta["duration"], *meta["hours"], *meta["additional_notes"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
