#!/usr/bin/env python3
"""Search GVI Electric New Zealand public vehicle listings."""
import html
import unicodedata
import argparse
from collections import Counter
from html import unescape
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.gvielectric.kiwi"
BASE = "https://" + HOST
URL = BASE + "/vehicles"
OWNER = "GVI Electric"
NOTICE = ("Undated dealer listings in NZ dollars. + ORC means on-road costs are extra. "
          "Supply, condition, battery health and update time unknown. "
          "Listings can move between pages during retrieval.")
NUMBER = r"[0-9]{1,3}(?:,[0-9]{3})*"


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


def vehicle(card, title):
    if "\ufffd" in unescape(card):
        raise ValueError("unreadable text")
    links = re.findall(r'<a href="(/vehicle/[^"]*)"', card)
    if (len(links) != 2 or links[0] != links[1]
            or not re.fullmatch(r"/vehicle/[A-Za-z0-9-]+/[0-9]+\?s=1", links[0])):
        raise ValueError("unconfirmed vehicle links")
    link = links[0]
    heading, = re.findall(r'<h6\b[^>]*> ([^<]+) </h6>', card)
    if not title or not re.match(r"[0-9]{4} \S", title) or not plain(heading).startswith(plain(title)):
        raise ValueError("unconfirmed vehicle title")
    badges, = re.findall(r'<div class="vehicle-badges">(.*?)</div>', card)
    flags = re.findall(r'<img class="(on-sale|arriving)" ', badges)
    if len(flags) != badges.count("<img") or (badges and not flags):
        raise ValueError("unknown listing badge")
    price, = re.findall(r'price-wrapper"> (.*?) <div class="clearfix">', card)
    match = re.fullmatch(
        r'<span class="price"><span class="(special|retail)"><span class="amount">(\$' + NUMBER +
        r')<span class="on-road-costs"> ([^<]+)</span></span></span></span>'
        r'(?: <span class="vehicle-save">([^<]+)</span>)? </span>', price)
    if not match:
        raise ValueError("unverified price or on-road costs")
    kind, amount, orc, saving = match.groups()
    if (kind == "special") != ("on-sale" in flags) or not orc.strip():
        raise ValueError("unconfirmed price label")
    km, specs = single_specs(card)
    fields = [part.strip() for part in specs.split(",")]
    fuel = fields[1] if len(fields) >= 2 and fields[1] in ("Electric", "Hybrid") else None
    return dict(title=title, heading=unescape(heading), listing_url=BASE + link, badges=flags, price_display=amount, price_kind=kind,
                fuel=fuel, saving_display=unescape(saving) if saving else None,
                on_road_costs=unescape(orc), kilometres=km, specifications=specs)


def single_specs(card):
    raw, = re.findall(r'<div class="vehicle-specs"> <div class="small-12 columns"> ([^<]+) </div>', card)
    match = re.fullmatch(f"({NUMBER})km, (.+)", raw)
    if not match:
        raise ValueError("unverified distance or units")
    return int(match[1].replace(",", "")), unescape(match[2])


def parse(page, number, offset, *, previous_ids=None, require_fuel=False):
    page = " ".join(page.split())
    if not page.endswith("</html>"):
        raise ValueError("truncated results")
    visible = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I)
    if re.search(r"<(?:h1|title)\b[^>]*>[^<]*(?:service unavailable|internal server error|bad gateway)", visible, re.I):
        raise ValueError("Catalogue outage heading")
    if re.search(r"""\bclass\s*=\s*["'](?:[^"']*\s)?search-type(?:\s|["'])""", visible, re.I):
        raise ValueError("Unexpected filter on the full vehicle catalogue")
    if 'class="row no-results-area"' in visible:
        panel, = re.findall(r'<div class="row no-results-area">(.*?)</div>', visible)
        if (number != 1 or offset or 'class="vehicles-wrapper"' not in visible
                or "<h2>Oops... No Results Found</h2> <p>Your search returned no results.</p>" not in panel
                or re.search(r"results-count|<ul\b[^>]*vehicle-list|/vehicle/|btn-next|btn-current|"
                             r"""rel\s*=\s*['"]?next|unavailable|unable to load|maintenance""", visible, re.I)):
            raise ValueError("Inconsistent empty vehicle listing")
        return 0, 0, [], []
    first, last, total = map(int, next_range(visible))
    current = re.findall(r'<span class="btn-current">([0-9]+)</span>', visible)
    section, = re.findall(r'<ul class="vehicle-list no-jumbo-feature">(.*?)</ul>', visible)
    cards = re.findall(r'<li\b[^>]*>(.*?)</li>', section)
    if (not cards or first != offset + 1 or last > total or last - offset != len(cards)
            or len(cards) != section.count("<li") or len(cards) != section.count("</li>")
            or (current != [str(number)] and (current or first != 1 or last != total))
            or ('class="btn-next"' in visible) != (last < total)):
        raise ValueError("inconsistent page range, navigation or card count")
    parsed, skipped = [], []
    for pos, card in enumerate(cards, first):
        titles = re.findall(r'<img [^>]*alt="([^"]+)"', card)
        title = unescape(titles[0]).strip() if titles else None
        try:
            row = vehicle(card, title)
            ident = row["listing_url"].split("/")[-1]
            parsed.append((pos, ident, row))
        except ValueError as exc:
            skipped.append(dict(position=pos, title=title if title and "\ufffd" not in title else None,
                                reason=str(exc)))
    counts = Counter(ident for _, ident, _ in parsed)
    if previous_ids is not None:
        if previous_ids.intersection(counts):
            raise ValueError("repeated vehicle IDs across pages")
        previous_ids.update(counts)
    rows = []
    for pos, ident, row in parsed:
        if counts[ident] > 1:
            reason = "repeated vehicle ID on page"
        elif require_fuel and not row["fuel"]:
            reason = "unverified fuel label"
        else:
            rows.append(row)
            continue
        skipped.append(dict(position=pos, title=row["title"], reason=reason))
    skipped.sort(key=lambda issue: issue["position"])
    return last, total, rows, skipped


def next_range(page):
    counts = re.findall(r'<span class="results-count"> (.*?) </span>', page)
    if not counts or len(set(counts)) != 1:
        raise ValueError("missing or conflicting range labels")
    match = re.fullmatch(r"<i>Results</i> ([0-9]+) to ([0-9]+) of ([0-9]+)", counts[0])
    if not match:
        raise ValueError("changed result count")
    return match.groups()


def fetch_text(url, **kwargs):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **kwargs)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested URL or filters")
    return body.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--query", help="part of vehicle title, e.g. Nissan Leaf")
    parser.add_argument("--sale", action="store_true", help="only listings with sale badges and special prices")
    parser.add_argument("--arriving", action="store_true", help="only listings with an arriving badge")
    parser.add_argument("--fuel", type=plain, choices=["electric", "hybrid"], help="dealer specification label")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        query = plain(args.query)
        if (args.query is not None and not query) or not 1 <= args.limit <= 500:
            raise Invalid("Use nonblank title text and a limit from 1 to 500")
        rows, skipped, sources = [], [], []
        previous_ids = set()
        offset, total = 0, None
        for number in range(1, 21):
            url = URL if number == 1 else f"{URL}?Page={number}"
            page = fetch_text(url, allowed_hosts={HOST}, timeout=12, max_bytes=2000000)
            offset, count, vehicles, issues = parse(page, number, offset, previous_ids=previous_ids,
                                                    require_fuel=bool(args.fuel))
            if total is not None and total != count:
                raise ValueError("catalogue total changed during retrieval")
            total = count
            rows.extend(vehicles)
            skipped.extend(issues)
            sources.append(url)
            if offset == total:
                break
        else:
            raise ValueError("catalogue exceeds the 20 page safety limit")
        matches = [r for r in rows if query in plain(r["heading"])
                   and (not args.arriving or "arriving" in r["badges"])
                   and (not args.fuel or args.fuel == plain(r["fuel"]))
                   and (not args.sale or r["price_kind"] == "special")]
        meta = provenance(URL, OWNER)
        meta.update(total=total, matched=len(matches), returned=min(args.limit, len(matches)),
                    truncated=len(matches) > args.limit, currency="NZD", paging_complete=True,
                    source_pages=sources, skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                    notice=NOTICE)
        if not total:
            meta["notice"] += " No vehicles listed. Stock is unknown."
        elif not matches:
            if skipped:
                return error_envelope(6, "No verified match in partial catalogue", meta)
            return error_envelope(2, "No matching advertised vehicles", meta)
        return result_envelope(matches[:args.limit], meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify catalogue: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        if m.get("partial"):
            print("Partial catalogue. Skipped", m["skipped_count"], m["skipped"])
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print(m["returned"], "of", m["matched"], "matches across", m["total"], "source listings")
            print(m["notice"])
            for row in data["results"]:
                print(row["heading"], row["price_display"], row["on_road_costs"], ", ".join(row["badges"]),
                      str(row["kilometres"]) + " km", row["specifications"], row["listing_url"], sep=" | ")
                if row["saving_display"]:
                    print("Dealer offer •", row["saving_display"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
