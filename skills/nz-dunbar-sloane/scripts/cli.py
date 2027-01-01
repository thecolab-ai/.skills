#!/usr/bin/env python3
"""List recent Dunbar Sloane sales or search one catalogue page."""
import argparse
from collections import Counter
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "auctions.dunbarsloane.co.nz"
BASE = "https://" + HOST
INDEX = BASE + "/previous-auctions"
OWNER = "Dunbar Sloane"
MONEY = r"\$(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{2})?"
NOTE = ("Published catalogue in NZD. Realised prices exclude premium. Closed bids do not "
        "confirm sale. No live bids. Missing estimates and results are unknown.")
BOARD = ("Previous Auctions can include current sales. Dates as listed in New Zealand. "
         "Catalogue and result availability unknown until checked.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def read_source(url):
    data, _, final = nzfetch.fetch_bytes(url, timeout=15, max_bytes=2000000, allowed_hosts={HOST})
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != "https" or received.netloc != HOST
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(received.query, keep_blank_values=True, errors="strict")
            != parse_qs(requested.query, keep_blank_values=True, errors="strict")):
        raise ValueError("Redirect changed the requested page or search")
    return data.decode("utf-8-sig")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(value):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())


def plain(value):
    """Compare already decoded catalogue text without changing its printed form."""
    value = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", value)
    value = unicodedata.normalize("NFKD", value)
    value = "".join(c for c in value if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", value).casefold().split())


def single(pattern, source):
    matches = re.findall(pattern, source, re.S)
    if len(matches) != 1 or not text(matches[0]):
        raise ValueError("missing or ambiguous field")
    return text(matches[0])


def sale_row(card, key, sale):
    title = single(r'<h2 class="card-title">(.*?)</h2>', card)
    label = single(r'<h3 class="card-subtitle [^"]*">(.*?)</h3>', card)
    require(re.search(r"\b20[0-9]{2}\b", label), "missing sale year")
    badges = re.findall(r'<span class="badge bg-secondary">(Timed Auction|Live Auction)</span>', card)
    return dict(sale_id=key, title=title, dates=label, url=BASE + "/" + key,
                auction_type=badges[0] if len(badges) == 1 else None)


def lot_row(card, key, sale):
    path = f"/{sale}/catalogue/{key}"
    links = re.findall(r'<a href="([^"?]+)(?:\?[^"]*)?">', card)
    require(links == [path, path] and f'id="{key}"' in card, "unverified lot link")
    number = single(r'<p class="card-subtitle [^"]*">(.*?)</p>', card)
    require(number == key, "inconsistent lot number")
    body, = re.findall(r'<p class="card-text">(.*?)</p>', card, re.S)
    title, sep, after = body.partition("<br />")
    require(sep and text(title), "missing description")
    estimate = text(after) or None
    if estimate:
        require(re.fullmatch(rf"Estimate: {MONEY} - {MONEY}", estimate), "unrecognised estimate")
    realised = closed = closing_label = None
    if 'class="card-footer' in card:
        require(card.count('class="card-footer') == 1, "ambiguous result")
        if 'class="card-footer realised"' in card:
            realised = single(r'<div class="card-footer realised">(.*?)</div>', card)
            require(re.fullmatch(rf"Realised: {MONEY} \+ premium", realised), "unexpected result")
        elif 'class="card-footer timed-info"' in card:
            bid = single(r'<div class="bid">(.*?)</div>', card)
            labels = re.findall(r'<div class="closing">.*?<small>([^<>]+)</small>\s*</div>', card, re.S)
            if len(labels) == 1 and re.fullmatch(r"\d{1,2} [A-Za-z]+ \d{1,2}:\d{2} [ap]m \(NZ[SD]T\)", text(labels[0])):
                closing_label = text(labels[0])
            if bid.startswith("Closed"):
                require("This lot is now closed" in card and
                        re.fullmatch(rf"Closed(?:: {MONEY})? \([0-9]+ bids?, reserve (?:not )?met\)", bid),
                        "incomplete closed bid")
                closed = bid
            else:
                require(bid.startswith(("Current Bid:", "Starting Bid:")), "unexpected bid label")
        else:
            raise ValueError("unrecognised result format")
    elif re.search("Realised:|Closed:", card):
        raise ValueError("unrecognised price markup")
    return dict(lot=key, description=text(title), estimate=estimate, realised=realised,
                closed_bid=closed, closing_label=closing_label, url=BASE + path)


def page_info(page, args, meta):
    require(f'data-sale="{args.sale}"' in page, "wrong sale")
    (title, dates), = re.findall(r'<h1 class="page-header">([^<]*)(?:<br />)?<small class="text-muted">(.*?)</small></h1>',
                              page, re.S)
    require(text(title) and re.search(r"\b20[0-9]{2}\b", text(dates)), "unverified auction heading")
    inputs = re.findall(r'<input [^>]*name="text"[^>]*>', page)
    require(inputs, "missing search control")
    for tag in inputs:
        value = re.search(r' value="([^"]*)"', tag)
        require((unescape(value[1]) if value else "") == args.query, "search text mismatch")
    pages = re.findall(r"Page (\d+) of (\d+)", page)
    totals = re.findall(r"<span>(\d+) Lots?</span>", page)
    if pages:
        require(len(pages) == 2 and pages[0] == pages[1] and not totals, "inconsistent page controls")
        number, last = map(int, pages[0])
        require(1 <= number <= last and last > 1, "invalid pagination")
    else:
        require(len(totals) == 1, "unknown catalogue size")
        number = last = 1
    if number == last and re.search(r"""\brel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b""", page, re.I):
        raise ValueError("Continuation after the final catalogue page")
    if args.page != number:
        raise Invalid(f"Page unavailable. Catalogue has {last} page(s)")
    if totals == ["0"]:
        if re.search(r"""\brole\s*=\s*["']?alert\b[^>]*>\s*(?:search\s+)?"""
                     r"""(?:service unavailable|unable to load|temporarily unavailable)""", page, re.I):
            raise ValueError("Catalogue unavailable")
        panel, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
        if re.search(r"""\b(?:unavailable|unable to load|access denied|try again later|load more)\b|(?:rel|aria-label)\s*=\s*['"]?next\b|<a\b[^>]*>\s*next\b""", panel, re.I):
            raise ValueError("Unavailable or paginated results")
        alert = ('<div class="alert alert-info" role="alert"><h4>No Lots Found</h4> '
                 'Sorry there are no lots that match your search criteria, please try again.</div>')
        require(panel.rstrip().endswith(alert) and panel.count(alert) == 1
                and not re.search(r"data-ln=|col mb-4|lot-grid|pagination|maintenance", panel, re.I),
                "Contradictory empty catalogue")
        meta.update(sale_id=args.sale, title=text(title), dates=text(dates), page=1, pages=1,
                    next_page=None, paging_complete=True, total=0, notice="No lots listed. Availability unknown. " + NOTE)
        return []
    grid, = re.findall(r'<div class="lot-grid [^"]*">(.*?)(?:<form method="get">|</main>)', page, re.S)
    cards = grid.split('<div class="col mb-4">')[1:]
    require(0 < len(cards) <= 100 and (len(cards) == 100 or number == last)
            and (not totals or len(cards) == int(totals[0]))
            and grid.count('data-ln="') <= len(cards), "incomplete lot grid")
    meta.update(sale_id=args.sale, title=text(title), dates=text(dates), page=number, pages=last,
                next_page=number + 1 if number < last else None, paging_complete=number == last,
                total=int(totals[0]) if totals else None, notice=NOTE)
    return cards


def parse(page, args, url):
    require(page.rstrip().endswith("</html>") and "</main>" in page,
            "incomplete page")
    page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", page, flags=re.I | re.S)
    meta = provenance(url, OWNER)
    if args.sale:
        cards = page_info(page, args, meta)
        pattern = r'data-ln="([A-Za-z0-9_-]+)"'
        convert = lot_row
    else:
        require('class="nav-link active" role="presentation" href="/previous-auctions"' in page
                and not re.search(r"""pagination|rel=["']next|[?&]page=|load more|name="page"\s""", page, re.I),
                "unexpected sale index or paging")
        body = page.split("</main>")[0]
        cards = body.split('<div class="card auction-card mb-3">')[1:]
        require(body.count('class="card auction-card') == len(cards), "missing sale cards")
        require(cards, "No verifiable auction listings")
        meta.update(total=len(cards), paging_complete=True, notice=BOARD)
        pattern = r'href="/([0-9]+)">Auction Details</a>'
        convert = sale_row
    require(page.count("\ufffd") == sum(card.count("\ufffd") for card in cards),
            "unreadable text outside auction cards")
    keys = [re.findall(pattern, card) for card in cards]
    counts = Counter(k for group in keys for k in group)
    rows, skipped = [], []
    for pos, (card, ids) in enumerate(zip(cards, keys), 1):
        try:
            require(len(ids) == 1 and counts[ids[0]] == 1, "missing or duplicate identifier")
            require("\ufffd" not in card, "unreadable card text")
            rows.append(convert(card, ids[0], args.sale))
        except ValueError as exc:
            skipped.append(dict(position=pos, ids=ids, reason=str(exc)))
    meta.update(timezone="Pacific/Auckland", page_entries=len(cards), returned=len(rows),
                skipped=skipped, skipped_count=len(skipped), partial=bool(skipped))
    if args.contains:
        field = "description" if args.sale else "title"
        term = plain(args.contains)
        rows = [row for row in rows if term in plain(row[field])]
        meta.update(contains=args.contains, returned=len(rows))
        meta["notice"] += f" Local {field} filter on this page only. Source totals are before filtering."
        if not rows:
            message = f"No verified {field} match on this page."
            if meta.get("next_page"):
                message += f" Continue with --page {meta['next_page']}."
            return error_envelope(6 if skipped else 2, message, meta)
    elif args.query:
        meta["notice"] += " Site search can vary with spelling and macrons. Use --contains for printed descriptions."
    if not rows and skipped:
        return error_envelope(6, "No verified entries on this page.", meta)
    return result_envelope(rows, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--sale", help="Numeric sale ID from Previous Auctions")
    search = parser.add_mutually_exclusive_group()
    search.add_argument("--query", type=str.strip, help="Auction house catalogue search")
    search.add_argument("--contains", type=str.strip, help="Match a sale title or lot description on this page locally")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if args.sale is not None and not re.fullmatch("[0-9]{1,9}", args.sale):
            raise Invalid("Use a numeric sale ID")
        if not 1 <= args.page <= 1000 or not args.sale and (args.page != 1 or args.query):
            raise Invalid("Use --sale with catalogue search and pages 1 to 1000")
        term = args.query if args.query is not None else args.contains
        if term is not None and not (1 <= len(term) <= 120 and term.isprintable()):
            raise Invalid("Enter 1 to 120 printable search characters")
        if args.contains is not None and not plain(args.contains):
            raise Invalid("Supply text to match after removing quotes and dashes")
        args.query = args.query or ""
        if args.sale:
            url = f"{BASE}/{args.sale}/catalogue?" + urlencode(dict(text=args.query, page=args.page))
        page = read_source(url)
        return parse(page, args, url)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify auction page: {exc}", provenance(url, OWNER))


def main(argv):
    d = lookup(argv)
    m = d["meta"]
    if "--json" in argv:
        print(json.dumps(d, ensure_ascii=False))
    elif "error" in d:
        print(d["error"]["message"], file=sys.stderr)
        if m.get("skipped"):
            print("Skipped", m["skipped_count"], m["skipped"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["notice"])
        if "sale_id" in m:
            print(m["title"], m["dates"], "page", m["page"], "of", m["pages"])
        print(m["returned"], "of", m["page_entries"], "on page")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for r in d["results"]:
            if "lot" in r:
                print(r["lot"], r["description"], r["estimate"] or "estimate unknown",
                      r["realised"] or r["closed_bid"] or "result unknown", r["url"], sep=" | ")
                if r["closing_label"]:
                    print("Closing time as printed", r["closing_label"])
            else:
                print(r["sale_id"], r["dates"], r["title"], r["auction_type"] or "type unknown", r["url"], sep=" | ")
    return d.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
