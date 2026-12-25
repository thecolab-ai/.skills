#!/usr/bin/env python3
"""Look up New Zealand KiwiSaver funds on Sorted Smart Investor."""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from datetime import datetime
from html import unescape
from pathlib import Path
from urllib.parse import urlencode
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.smartinvestor.sorted.org.nz/kiwisaver-and-managed-funds/"
PUBLISHER = "Office of the Retirement Commissioner (Sorted Smart Investor)"
LICENCE = "© Office of the Retirement Commissioner. Source permissions apply."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


FUND_ID = r"SCH[0-9]+/OFR[0-9]+/FND[0-9]+"
HOST = "www.smartinvestor.sorted.org.nz"
FETCH = dict(allowed_hosts=[HOST], timeout=10, max_bytes=2_000_000)


def single(pattern, text, label):
    values = re.findall(pattern, text, re.S)
    if len(values) != 1:
        raise ValueError(f"Expected one {label}")
    return values[0]


def plain(text):
    value = " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split())
    if not value or "\ufffd" in value:
        raise ValueError("Unreadable fund name or scheme")
    return value


def category(html):
    tags = re.findall(r'<div class="tag">(?:<span class="sr-only">Tag -</span>)?([^<]*)</div>', html)
    if len(tags) not in (1, 2) or tags[0].strip() != "KiwiSaver":
        raise ValueError("Missing or unexpected KiwiSaver tags")
    return plain(tags[1]) if len(tags) == 2 and unescape(tags[1]).strip() else None


def parse_card(card):
    if not isinstance(card, str) or 'class="card__footer"' not in card:
        raise ValueError("Incomplete fund card")
    scheme = single(r'<p class="no-margin colour--grey-mid-dark smaller">([^<]+)</p>', card, "scheme")
    key, name = single(
        rf'<a href="/kiwisaver-and-managed-funds/({FUND_ID})/"[^>]*>\s*'
        r'<h3 class="card__title colour--blue-dark">([^<]+)', card, "fund link")
    return dict(id=key, fund=plain(name), scheme=plain(scheme), category=category(card),
                url=SOURCE_URL + key + "/")


def parse_page(data, page):
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise ValueError("Missing Smart Investor search results")
    if data.get("error") or data.get("errors"):
        raise ValueError("Smart Investor reported a search error")
    if any(type(data.get(k)) is not int for k in ("current_page", "results_per_page", "total")):
        raise ValueError("Missing Smart Investor page counts")
    size, total = data["results_per_page"], data["total"]
    if data["current_page"] != page or size < 1 or total < 0:
        raise ValueError("Unexpected Smart Investor page or count")
    remaining = total - (page - 1) * size
    if remaining <= 0 and page > 1:
        raise InputError("Page outside search results")
    more = remaining > size
    next_page = page + 1 if more else None
    if (len(data["results"]) != min(size, remaining) or data.get("has_more") is not more
            or "next_page" not in data or data["next_page"] != next_page
            or "previous_page" not in data or data["previous_page"] != (page - 1 or None)):
        raise ValueError("Incomplete or inconsistent KiwiSaver search page")
    # Count IDs before validating tags, so a damaged copy cannot legitimise its twin.
    ids = []
    for card in data["results"]:
        match = re.search(rf'href="/kiwisaver-and-managed-funds/({FUND_ID})/"', card) if isinstance(card, str) else None
        ids.append(match[1] if match else None)
    counts = Counter(ids)
    rows, skipped = [], []
    for position, (card, key) in enumerate(zip(data["results"], ids), 1):
        try:
            if key and counts[key] > 1:
                raise ValueError("Duplicate KiwiSaver fund on page")
            rows.append(parse_card(card))
        except ValueError as exc:
            skipped.append(dict(position=position, id=key, reason=str(exc)))
    if not rows and skipped:
        raise ValueError(f"No readable KiwiSaver cards. {skipped[0]['reason']}")
    return rows, dict(total=total, page=page, next_page=next_page, last_page=not more,
                      partial=bool(skipped), skipped=len(skipped), skipped_cards=skipped,
                      all_matches_returned=len(rows) == total, source_date=None)


def parse_fund(page, key, today):
    url = SOURCE_URL + key + "/"
    if ('</html>' not in page or single(r'<link rel="canonical" href="([^"]+)"', page,
                                        "canonical link") != url):
        raise ValueError("Incomplete or mismatched fund page")
    name, scheme = single(r'<h1><b>(.*?)</b></h1>\s*<h2 class="paragraph colour--grey-mid">(.*?)</h2>',
                          page, "fund heading")
    fund_category = category(page)
    date_text = single(r'in five years up to (\d{1,2} [A-Za-z]+ \d{4})? – after fees and taxes',
                       page, "five-year period end")
    end = datetime.strptime(date_text, "%d %B %Y").date() if date_text else None
    if end and end > today:
        raise ValueError(f"Future reporting period ending {end}")
    if ("over a year if you had $40,000 in this fund" not in page or
            "average each year to investors" not in page or "after fees and taxes (28% PIR)" not in page):
        raise ValueError("Fee balance or return basis changed")
    foot = single(r'<tfoot>\s*<tr>\s*<td>\s*<h4[^>]*>Total combined fees</h4>(.*?)</tfoot>',
                  page, "fee total")
    values = re.findall(r'<div class="h3 colour--purple-dark no-margin"><b>([^<]+)</b>', foot)
    if (len(values) != 2 or not re.fullmatch(r"\d+\.\d{2}%", values[0]) or
            not re.fullmatch(r"\$\d{1,3}(?:,\d{3})*\.\d{2}", values[1])):
        raise ValueError("Unexpected fee amounts")
    fees = re.findall(r'<p class="sr-only">Fees ([^ ]+) for this fund\.', page)
    if fees != [values[0]] * 2:
        raise ValueError("Fee summaries do not match combined fees")
    returns = re.findall(r'<p class="sr-only">Five-year returns (-?\d+\.\d{2}%) for this fund\.', page)
    missing = page.count('<p class="sr-only">No five-year returns data is available for this fund.')
    if missing == 2 and not returns:
        annual = None
    elif end and not missing and len(returns) == 2 and returns[0] == returns[1]:
        annual = returns[0]
    else:
        raise ValueError("Missing or conflicting five-year return summaries")
    risk = single(r'aria-label="This fund has a risk indicator of ([1-7]) out of 7\.', page, "risk indicator")
    return dict(id=key, fund=plain(name), scheme=plain(scheme), category=fund_category, url=url,
                annual_fee_on_nzd_40000=values[0], annual_fee_nzd_on_40000=values[1][1:].replace(",", ""),
                five_year_average_annual_return_after_fees_and_28pct_pir=annual,
                returns_period_end=end.isoformat() if end else None, risk_indicator_out_of_7=int(risk))


def lookup(argv):
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("search", help="find KiwiSaver funds by keyword")
    search.add_argument("keyword")
    search.add_argument("--page", type=int, default=1)
    fund = sub.add_parser("fund", help="read the fees, five-year returns and risk for one fund")
    fund.add_argument("id", help="SCH…/OFR…/FND… identifier from search")
    for command in (search, fund):
        command.add_argument("--json", action="store_true")
    url = SOURCE_URL

    def meta():
        return provenance(url, PUBLISHER, licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            if not 1 <= len(args.keyword.strip()) <= 100 or args.page < 1:
                raise InputError("Enter a keyword of 1–100 characters and a positive page number")
            url += "get_results/?" + urlencode(dict(managedFundTypes="kiwisaver", fundTypes="all",
                                                   keyword=args.keyword.strip(), page=args.page))
            rows, info = parse_page(empty_page.no_error(nzfetch.fetch_json(url, **FETCH, same_page=True), ignore=("has_more",)), args.page)
        else:
            if not re.fullmatch(FUND_ID, args.id):
                raise InputError("Supply the SCH…/OFR…/FND… identifier from search")
            url += args.id + "/"
            page = nzfetch.fetch_text(url, **FETCH, same_page=True)
            today = datetime.now(NZ).date()
            row = parse_fund(page, args.id, today)
            rows = [row]
            info = dict(total=1, timezone="Pacific/Auckland",
                        last_page=True, all_matches_returned=True)
            if row["returns_period_end"]:
                info["latest_data"] = row["returns_period_end"]
                if (today - datetime.fromisoformat(row["returns_period_end"]).date()).days > 185:
                    info["warning"] = "Reporting period ended over 185 days ago. Newer figures may exist."
        if not rows:
            info["warning"] = " No matching KiwiSaver funds listed. Current coverage unknown."
        return result_envelope(rows, dict(meta(), returned=len(rows), **info))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    result = lookup(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        if "warning" in meta:
            print(meta["warning"])
        print(f"{meta['returned']} of {meta['total']} from Sorted Smart Investor")
        if "page" in meta:
            print(f"Page {meta['page']}, next {meta['next_page'] or 'none'}. Search index date unknown.")
            for card in meta["skipped_cards"]:
                print(f"Partial results. Skipped card {card['position']} "
                      f"({card['id'] or 'unknown ID'}) because {card['reason']}")
        for row in result["results"]:
            print(f"{row['scheme']} | {row['fund']} ({row['category'] or 'category unavailable'}) | {row['id']}")
            print(row["url"])
            if "returns_period_end" in row:
                annual = row["five_year_average_annual_return_after_fees_and_28pct_pir"]
                print(f"Annual fees on NZD 40,000 {row['annual_fee_on_nzd_40000']} "
                      f"(NZD {row['annual_fee_nzd_on_40000']}) | risk {row['risk_indicator_out_of_7']}/7")
                if not row["returns_period_end"]:
                    print("Five-year return and period end unavailable")
                    continue
                print(f"Five years to {row['returns_period_end']} NZ, annual average after fees and tax "
                      f"(28% PIR) {annual or 'unavailable'}")
        print(f"{meta['source_url']} retrieved {meta['retrieved_at']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
