#!/usr/bin/env python3
"""Read Palm Beach Ferries single passenger fares and freight guide."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "palmbeachferries.com.au"
URL = "https://palmbeachferries.com.au/prices/"
TERMS = "https://palmbeachferries.com.au/general-terms-conditions/"
LICENCE = "Palm Beach Ferries. No open licence stated."
NOTICE = ("Single fares in AUD. No eligibility or availability check. The Hop is only between Wagstaffe "
          "and Ettalong Beach. Freight prices are a separate guide, subject to crew discretion. "
          "Fare year as printed. Exact dates of effect unknown.")
ROUTES = {"Ettalong Ferry Service": "Palm Beach – Wagstaffe – Ettalong",
          "Basin Ferry Service": "Palm Beach – Bennetts – Bonnie Doon – Basin – Currawong – Mackerel"}
MONEY = r"\$(?:0|[1-9]\d*)\.\d{2}"

# Check for withdrawal before stripping the price markup.
WITHDRAWN = re.compile(
    r"<(?:del|s|strike|template)\b|\shidden\b|aria-hidden\s*=\s*['\"]?true\b"
    r"|display\s*:\s*none|visibility\s*:\s*hidden|line-through", re.I)
PAGING = re.compile(
    r"""\brel\s*=\s*(?:next\b|"[^"]*\bnext\b|'[^']*\bnext\b)|\bclass\s*=\s*['"]?pagination""", re.I)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def tickets(table):
    # The operator's accordion is initially collapsed. Check the tables inside it.
    hidden = any(WITHDRAWN.search(tag) for tag in re.findall(r"<(?:table|tbody)\b[^>]*>", table))
    lines = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    if len(lines) != table.count("<tr"):
        raise ValueError("Incomplete price rows")
    cells = [[text(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)] for row in lines]
    if sum(map(len, cells)) != table.count("<td"):
        raise ValueError("Incomplete price cells")
    (service,), (route,), heading, *prices = cells
    expected = ["Adult", "Child", "Concession"]
    if service == "Ettalong Ferry Service":
        expected.append("Hop*")
    if (ROUTES.get(service) != route or heading != ["", "Single Ticket"]
            or [row[0] for row in prices] != expected):
        raise ValueError("Unexpected service, route or ticket categories")
    rows = []
    for price, markup in zip(prices, lines[3:]):
        label = price[0]
        amount = price[1] if len(price) == 2 else ""
        if hidden or WITHDRAWN.search(markup) or not re.fullmatch(MONEY, amount):
            amount = None
        hop = label == "Hop*"
        rows.append(dict(service=service, route="Wagstaffe – Ettalong Beach" if hop else route,
                         ticket=label, single_fare=amount))
    return rows


def freight(body):
    section, = re.findall(r"Freight & Cartage</h3>(.*?)</section>", body, re.S)
    intro, *cards = re.split(r'(?=<div\b[^>]*\sclass="block card-single")', section)
    guide = text(intro)
    if "discretion of our crew" not in guide or "guide" not in guide or len(cards) != 4:
        raise ValueError("Changed freight guide")
    rows = []
    for card in cards:
        badges = re.findall(r'<li\b[^>]*\sclass="badge [^>]+>(.*?)</li>', card, re.S)
        amount = text(badges[0]) if len(badges) == 1 else ""
        if WITHDRAWN.search(card) or not re.fullmatch(MONEY, amount):
            amount = None
        name, = re.findall(r'<h3 [^>]+class="card__title [^"]*">(.*?)</h3>', card, re.S)
        description, = re.findall(r'<div class="card__description prose">(.*?)</div>', card, re.S)
        examples = [text(x) for x in re.findall(r"<li>(.*?)</li>", description, re.S)]
        if (not examples or not all(examples) or len(examples) != description.count("<li")
                or not text(description).startswith("For Example")):
            raise ValueError("Incomplete freight examples")
        rows.append(dict(category=text(name), price=amount, examples=examples))
    if [r["category"] for r in rows] != ["Bicycles & similar", "Small", "Medium", "Large"]:
        raise ValueError("Unexpected freight categories")
    return guide, rows


def parse(page, year):
    page = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if (page.count("</html>") != 1 or page.count("<table") != 2 or "\ufffd" in page
            or PAGING.search(page)):
        raise ValueError("Incomplete or changed fare page")
    stamp, = re.findall(r"\b([1-9][0-9]{3}) Fares & Prices\s*</button>", page)
    if int(stamp) > year:
        raise ValueError("Fare sheet is dated in the future")
    warnings = []
    if int(stamp) < year:
        warnings.append(f"The operator lists {stamp} prices. Their validity in {year} is unknown.")
    intro, = re.findall(r"Fares & Prices for Palm Beach Ferries</h\d>(.*?)Chevron down", page, re.S)
    lines = re.findall(r"<li>(.*?)</li>", intro, re.S)
    payment = " · ".join(map(text, lines))
    if len(lines) != 2 or "onboard" not in payment or "Credit/Debit Card Transactions Only" not in payment:
        raise ValueError("Changed payment terms")
    first, second = re.findall(r"<table\b[^>]*>.*?</table>", page, re.S)
    rows = tickets(first) + tickets(second)
    if {r["service"] for r in rows} != set(ROUTES):
        raise ValueError("Missing or repeated route")
    skipped = [f"{r['service']} / {r['ticket']}" for r in rows if r["single_fare"] is None]
    rows = [r for r in rows if r["single_fare"] is not None]
    after = page.split("</table>")[-1]
    notes, = re.findall(r"Please note:(.*?)</p>", after, re.S)
    notes = text(notes)
    if not all(key in notes for key in ("Child age:", "Concession", "*Hop is a direct service between "
                                        "Wagstaffe and Ettalong Beach.", "Adult, Child & Concession applies.")):
        raise ValueError("Changed or missing passenger conditions")
    guide, categories = freight(after)
    skipped_freight = [item["category"] for item in categories if item["price"] is None]
    categories = [item for item in categories if item["price"] is not None]
    omitted = skipped + [f"Freight / {name}" for name in skipped_freight]
    if omitted:
        warnings.append(f"Partial fare sheet. Skipped prices ({len(omitted)}): " + ", ".join(omitted))
    return rows, dict(latest_data=stamp, warnings=warnings, payment=payment, conditions=notes, freight_note=guide,
                      freight=categories, freight_count=len(categories), partial=bool(omitted),
                      skipped_count=len(omitted), skipped_fares=skipped, skipped_freight=skipped_freight)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--service", choices=("ettalong", "basin", "hop"), type=str.lower,
                        help="filter passenger tickets only, ettalong includes the direct Hop")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Palm Beach Ferries", licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, max_bytes=500_000, timeout=16)
        meta = provenance(URL, "Palm Beach Ferries", licence=LICENCE)
        rows, info = parse(page, datetime.now(ZoneInfo("Australia/Sydney")).year)
        selected = [r for r in rows if not args.service or r["service"].lower().startswith(args.service)
                    or (args.service == "hop" and r["ticket"] == "Hop*")]
        meta.update(**info, currency="AUD", timezone="Australia/Sydney", terms_url=TERMS, notice=NOTICE,
                    ticket_total=len(rows) + len(info["skipped_fares"]), matched=len(selected), paging_complete=True)
        if not selected:
            return error_envelope(6, "No verified fare for the requested service.", meta)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, IndexError) as exc:
        return error_envelope(6, f"Cannot verify fare sheet: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    for warning in meta.get("warnings", []):
        # The common runner forwards stderr as warnings for JSON commands.
        print(f"Warning: {warning}", file=sys.stderr if "--json" in argv or "error" in data else sys.stdout)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{LICENCE}\n{URL} · {meta['latest_data']} · retrieved {meta['retrieved_at']}\n{NOTICE}")
        print(f"{meta['matched']} of {meta['ticket_total']} fares · {meta['payment']}")
        for row in data["results"]:
            print(f"{row['route']} · {row['ticket']} · {row['single_fare']}")
        print(f"{meta['conditions']}\n{TERMS}\n{meta['freight_note']}")
        for item in meta["freight"]:
            print(f"{item['category']} · {item['price']} · " + ", ".join(item["examples"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
