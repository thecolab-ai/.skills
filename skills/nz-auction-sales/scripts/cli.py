#!/usr/bin/env python3
"""Read reported NZ auction sales from AgentProp."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "AgentProp"
SITE = "https://agentprop.co.nz"
BASE = SITE + "/sold"
LOT = r"/auctions/[a-z0-9-]+/[a-z0-9-]+"
NOTE = ("NZD. Pacific/Auckland calendar dates. AgentProp tracks selected agencies only. "
        "Matches may extend beyond the named location. Figures may change and are not valuations. "
        "A null sale price means AgentProp did not publish an amount.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    text = " ".join(html.unescape(value).split())
    if not text:
        raise ValueError("Missing card text.")
    return text


def price(value):
    if not re.fullmatch(r"\$[1-9]\d{0,2}(?:,\d{3})*", value):
        raise ValueError("Missing or unsupported sale price.")
    return int(value[1:].replace(",", ""))


def card(path, block):
    if not re.fullmatch(LOT, path):
        raise ValueError("Unknown auction link.")
    address, = re.findall(r'<b class="pc-addr">([^<>]+)</b>', block)
    suburb, = re.findall(r'<span class="pc-meta">([^<>]+)</span>', block)
    more, = re.findall(r'<span class="pc-more">([^<>]+)</span>', block)
    agency, = re.findall(r'<span class="pc-agency">([^<>]+)</span>', block)
    stamp, = re.findall(r"<b>Sold at auction</b><span>([^<>]+)</span>", block)
    (amount, hidden), = re.findall(
        r'<span class="pc-num pc-bid"><span class="pc-lbl">Sold for</span>'
        r'(?:<b>([^<>]+)</b>(?:<small>[^<>]*</small>)?|<span class="pc-none">(—)</span>)</span>', block)
    datetime.strptime(stamp + " 2000", "%a, %d %b %Y")  # Validate even 29 Feb. The card omits year.
    return dict(address=clean(address), location_details=clean(suburb) + " · " + clean(more),
                agency=clean(agency), auction_date_label=stamp, auction_date=None, sold_nzd=None if hidden else price(amount),
                url=SITE + path)


def search(page, query, number):
    echoes = re.findall(r'<input type="search" name="q" value="([^"]*)"', page)
    if ([html.unescape(e) for e in echoes] != [query]
            or 'aria-current="page">Sold<small>' not in page):
        raise ValueError("Location or sold filter not confirmed.")
    (total, current, pages), = re.findall(
        r"<h2>([0-9,]+) propert(?:y|ies)(?:<small>Page (\d+) of (\d+)</small>)?</h2>", page)
    total = int(total.replace(",", ""))
    offset = 24 * (number - 1)
    if offset >= total:
        raise Invalid("No matching sales on this page.")
    if (number > 1 or current) and (current != str(number) or pages != str((total + 23) // 24)):
        raise ValueError("Inconsistent page count.")
    active = re.findall(r'<span class="here" aria-current="page">(\d+)</span>', page)
    if (total > 24 or active) and active != [str(number)]:
        raise ValueError("Page number not confirmed.")
    cards = re.findall(r'<a class="lot pcard" href="([^"]+)">(.*?)</a>', page, re.S)
    if (len(cards) != min(24, total - offset) or page.count('class="lot pcard"') != len(cards)
            or len({path for path, _ in cards}) != len(cards)):
        raise ValueError("Missing or duplicate sale cards.")
    last = offset + len(cards) == total
    links = re.findall(r'rel="next" href="([^"]+)"', page)
    if len(links) != int(not last):
        raise ValueError("Unexpected pagination.")
    if links:
        params = parse_qs(urlsplit(html.unescape(links[0])).query)
        if params.get("page") != [str(number + 1)] or params.get("q", [""]) != [query]:
            raise ValueError("Conflicting next page.")
    stamp, = re.findall(r'<p class="f-meta">[^<]*Updated (\d{1,2} [A-Z][a-z]{2})</p>', page)
    datetime.strptime(stamp + " 2000", "%d %b %Y")
    rows, skipped = [], []
    for position, (path, block) in enumerate(cards, 1):
        try:
            rows.append(card(path, block))
        except ValueError:
            skipped.append(path if re.fullmatch(LOT, path) else f"card {position}")
    if not rows:
        raise ValueError("No verifiable sale cards.")
    return rows, dict(total=total, page=number, paging_complete=last, complete=total == len(rows),
                      skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                      next_page=None if last else number + 1, site_update_label=stamp,
                      date_basis="Card dates and site update omit year. Use detail for the full sale date.")


def detail(page, url):
    if re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [url]:
        raise ValueError("Unexpected auction URL.")
    header, = re.findall(r'<header class="lot-head">(.*?)</header>', page, re.S)
    (label, agency), = re.findall(r'<span class="stamp done">Sold at auction</span>'
                                  r'<span>Auction ([^<>]+)</span><span>([^<>]+)</span>', header)
    address, = re.findall(r"<h1>([^<>]+)</h1>", header)
    more, = re.findall(r'<p class="sub">([^<>]+)</p>', header)
    sale, repeated = re.findall(r'<dt>Sold for</dt><dd><b>([^<>]+)</b>', page)
    if (sale, repeated) in {("No bid log", "—"), ("—", "—")}:
        amount = None
    elif sale == repeated:
        amount = price(sale)
    else:
        raise ValueError("Conflicting sale prices.")
    date = datetime.strptime(label, "%a, %d %b %Y").date()
    if date > nztime.now().date() or date.strftime("%a") != label[:3]:
        raise ValueError("Unverified auction date.")
    row = dict(address=clean(address), location_details=clean(more), agency=clean(agency),
               auction_date_label=label, auction_date=date.isoformat(), sold_nzd=amount, url=url)
    return [row], dict(total=1, paging_complete=True, complete=True, latest_data=date.isoformat(),
                       date_basis="Auction date on detail page")


def run(argv):
    url = BASE
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        sub = parser.add_subparsers(dest="command", required=True)
        find = sub.add_parser("search", allow_abbrev=False)
        find.add_argument("location", nargs="?")
        find.add_argument("--page", type=int, default=1)
        one = sub.add_parser("detail", allow_abbrev=False)
        one.add_argument("url")
        for cmd in (find, one):
            cmd.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        if args.command == "search":
            query = (args.location or "").strip()
            if args.page < 1 or (args.location is not None and
                                 (not any(c.isalpha() for c in query) or len(query) > 100)):
                raise Invalid("Use a suburb or city and a positive page number.")
            params = {"q": query} if query else {}
            if args.page > 1:
                params["page"] = args.page
            url += "?" + urlencode(params) if params else ""
        else:
            if not re.fullmatch(re.escape(SITE) + LOT, args.url):
                raise Invalid("Use an AgentProp auction URL from search.")
            url = args.url
        page = nzfetch.fetch_text(url, allowed_hosts={"agentprop.co.nz"}, timeout=12, max_bytes=1_000_000)
        if page.count("</html>") != 1:
            raise ValueError("Incomplete HTML.")
        rows, info = search(page, query, args.page) if args.command == "search" else detail(page, url)
        meta = provenance(url, OWNER)
        meta.update(**info, returned=len(rows), note=NOTE, terms_url=SITE + "/terms")
        return result_envelope(rows, meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify sold results: {exc}", provenance(url, OWNER))


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(meta["returned"], "of", meta["total"], "sales.", meta["date_basis"], NOTE)
        if meta.get("partial"):
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in out["results"]:
            amount = "price not disclosed" if row["sold_nzd"] is None else f"NZD {row['sold_nzd']:,}"
            print("{address} | {location_details} | {agency} | {auction_date_label} | Sold".format(**row), amount)
            print(row["url"])
        if meta.get("next_page"):
            print("Continue with --page", meta["next_page"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
