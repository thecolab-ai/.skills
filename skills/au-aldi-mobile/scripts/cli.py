#!/usr/bin/env python3
"""Read Australian ALDI Mobile 30-day Mobile and Family plans."""
import argparse
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import unstruck_prices, visible_html


HOST = "www.aldimobile.com.au"
URL = f"https://{HOST}/collections/mobile-plans"
OWNER = "ALDI Mobile (MEDION Australia Pty Ltd)"
LICENCE = "© ALDI Mobile/MEDION. Commercial use requires express written consent."
SCOPE = ("Mobile and Family cards only. Page update unknown. AUD per 30 days. Personal use in Australia, "
         "acceptable use policy applies. 5G needs coverage and device. Caps in Mbps, actual speeds vary. "
         "Family allowances shared. Check linked summaries for definitions, destinations and exclusions.")
CARD = re.compile(
    r"(?:Double Data on first (?P<times>\d+) eligible recharges )?"
    r"\$(?P<price>\d+) \$(?P=price) 5G (?P<plan>Mobile|Family) Plan (?P<data>\d+)GB "
    r"(?P<shared>shared )?data \+ Unlimited data rollover 30 day expiry(?:, up to (?P<services>\d+) services)? "
    r"Physical SIM or eSIM (?P=data)GB data with rollover(?: , to share)? "
    r"(?:Bonus (?P<bonus>\d+)GB on first (?P=times) recharges )?"
    r"5G enabled, speed caps apply Unlimited standard calls & SMS Included calls & SMS to selected "
    r"international destinations Buy now Learn more Full plan inclusion & call definitions within the "
    r"Critical Information Summary See inclusions Data (?P=data)GB Standard calls Unlimited Standard SMS "
    r"Unlimited Standard MMS (?P<mms>\d{1,3},\d{3}) International (?P<intl>shared )?calls & SMS to "
    r"(?P<unlimited>\d+) select destinations Unlimited International (?:shared )?calls & SMS to "
    r"(?P<limited>\d+) select destinations (?P<minutes>\d+) mins (?P<sms>\d+) SMS Speed cap "
    r"(?P<cap>\d+)Mbps Auto Recharge Available(?= |$)"
)
# HTML rel is a space-separated list of link types.
PAGING = re.compile(
    r"""(?<![\w-])rel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])"""
    r"""|\bhref\s*=\s*["']?[^"'<>\s]*[?&](?:amp;)?page=\d""", re.I
)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=1_500_000)
    target = urlsplit(final)
    source = urlsplit(url)
    if (target.scheme != source.scheme or target.hostname != source.hostname or target.query
            or target.path.removesuffix("/") != source.path.removesuffix("/")):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def price_aud(value):
    # Keep the original integer syntax. Never normalise a sign into whitespace.
    try:
        return int(value)
    except ValueError:
        quoted = value.strip().strip("\"'‘’“”").strip()
        match = re.fullmatch(r"(?:aud\s*\$?|a?\$)?\s*(\d+)(?:\.00)?", quoted, re.I)
        if not match:
            raise argparse.ArgumentTypeError("Enter a whole AUD price, e.g. 28 or $28.00")
        return int(match[1])


def destinations(page):
    """Read the international inclusions lists, excluding roaming packs."""
    headings = {
        "unlimited standard international calls and sms": "unlimited_calls_sms",
        "included standard international calls and sms": "limited_calls_sms",
        "included international landline calls only": "limited_landline_only",
    }
    groups = {}
    repeats = dict.fromkeys(headings.values(), 0)
    for heading in re.finditer(r"<h4>(.*?)</h4>", page, re.S):
        key = headings.get(plain(text(heading[1])))
        if not key:
            continue
        repeats[key] += 1
        match = re.match(r'\s*<p>(?:(?!</p>).)*</p>\s*<ul class="country_list">(.*?)</ul>',
                         page[heading.end():], re.S)
        if not match:
            raise ValueError("Missing international destination list")
        listing = match[1]
        names = [text(li) for li in re.findall(r"<li>(.*?)</li>", listing, re.S)]
        if (not names or not all(map(plain, names)) or listing.count("<li") != len(names)
                or groups.setdefault(key, names) != names):
            raise ValueError("Inconsistent international destinations")
    if not groups and "#internationalInclusions" not in page:
        return None
    if not groups or len(set(repeats.values())) != 1:
        raise ValueError("Missing international destination groups")
    names = [plain(name) for group in groups.values() for name in group]
    if len(set(names)) != len(names):
        raise ValueError("Duplicate international destinations")
    return groups


def read_card(block, groups=None):
    body = text(block)
    match = CARD.match(body)
    if not match or body.count("Auto Recharge Available") != 1:
        raise ValueError("Incomplete or changed plan card")
    plan = match["plan"]
    family = plan == "Family"
    price = int(match["price"])
    href = f"/products/{price}-5g-{plan.lower()}-plan"
    summary = f"https://m3.aldimobile.com.au/docs/critical_information_summary_-_aldimobile_{plan.lower()}_plans.pdf"
    if (any(bool(match[k]) != family for k in ("shared", "services", "intl"))
            or not price or not int(match["cap"]) or (family and not int(match["services"]))
            or bool(match["times"]) != bool(match["bonus"])
            or block.count(f'href="{href}"') != 2 or f'href="{summary}"' not in block):
        raise ValueError("Inconsistent plan details")
    if groups and (int(match["unlimited"]) != len(groups["unlimited_calls_sms"])
                   or int(match["limited"]) != len(groups["limited_calls_sms"]) + len(groups["limited_landline_only"])):
        raise ValueError("Destination lists disagree with plan card")
    return dict(plan=plan, price_aud=price, expiry_days=30, network="5G enabled",
                sim_types=["Physical SIM", "eSIM"], auto_recharge_available=True,
                max_services=int(match["services"]) if family else None, shared=family,
                base_gb=int(match["data"]), bonus_gb=int(match["bonus"]) if match["bonus"] else None,
                eligible_recharges=int(match["times"]) if match["times"] else None,
                speed_cap_mbps=int(match["cap"]), standard_calls_sms="Unlimited",
                standard_mms=int(match["mms"].replace(",", "")),
                international_unlimited_calls_sms_destinations=int(match["unlimited"]),
                international_limited_destinations=int(match["limited"]),
                international_minutes=int(match["minutes"]), international_sms=int(match["sms"]),
                product=f"https://{HOST}{href}", information_summary=summary)


def conditions(body, rows, today, skipped):
    rules = {}
    for plan in ("Mobile", "Family"):
        phrase = f"same {plan} Plan is added within 24 hours of previous plan expiry"
        if phrase not in body or not any(r["plan"] == plan for r in rows + skipped):
            raise ValueError("Missing plan or rollover conditions")
        rules[plan] = "Unlimited data rollover if " + phrase + "."
    if "move to a higher value plan data rollover may apply depending on eligibility criteria" not in body:
        raise ValueError("Check higher plan terms")
    rules["Mobile"] += " Higher value plans subject to eligibility."
    for plan in rules:
        if (f"{plan} Plans can be added to a Pay As You Go plan. If you have an existing Plan on your service "
                "and select another Plan before expiry, you will forfeit any remaining credits and/or data" in body):
            rules[plan] += " Changing plans before expiry forfeits remaining credits and/or data."
    if not any(r["bonus_gb"] is not None for r in rows) and "Double Data" not in body:
        return rules, None
    periods = set(re.findall(r"New services activated on selected 5G plans between (\d+ \w+ \d{4}) and "
                             r"(\d+ \w+ \d{4}) will receive Double Data on their first (\d+) eligible recharges", body))
    (start, end, times), = periods
    first, last = (datetime.strptime(d, "%d %B %Y").date() for d in (start, end))
    table, = set(re.findall(r"Customer Plan Plan Data Allowance Bonus Data (.*?) How do I claim my Double Data", body))
    if (last < first
            or set(re.findall(r"between (\d+ \w+ \d{4}) and (\d+ \w+ \d{4})", body)) != {(start, end)}
            or any(phrase not in body for phrase in (
                "within 24 hours of the expiration of any previous recharge Must occur consecutively",
                "Double Data starts on activation", "Double Data is added to the data rollover balance",
                "lower value plan than your current plan, you will lose your current data rollover balance",
                "move from an eligible plan to an ineligible plan, you will no longer receive the Double Data"))):
        raise ValueError("Check Double Data eligibility or offer dates")
    # Match the independent offer table by price and plan, not display order.
    entries = re.findall(r"\$(\d+) 5G (Mobile|Family) Plan (\d+)GB (\d+)GB", table)
    if not entries or " ".join(f"${p} 5G {k} Plan {b}GB {x}GB" for p, k, b, x in entries) != table:
        raise ValueError("Unrecognised Double Data table")
    bonuses = {(int(p), k): (int(b), int(x)) for p, k, b, x in entries}
    known = {(r["price_aud"], r["plan"]) for r in rows + skipped}
    if len(bonuses) != len(entries) or not bonuses.keys() <= known:
        raise ValueError("Unknown or duplicate Double Data plan")
    for row in rows.copy():
        price, kind = row["price_aud"], row["plan"]
        bonus = row["bonus_gb"]
        expected = (row["base_gb"], bonus) if bonus is not None else None
        if (bonuses.get((price, kind)) != expected
                or (bonus is not None and (row["eligible_recharges"] != int(times) or row["base_gb"] != bonus))):
            skipped.append(dict(price_aud=price, plan=kind))
            rows.remove(row)
    if not rows:
        raise ValueError("No verifiable plans after checking Double Data")
    switching = ""
    if "any of the eligible plans above and you will receive the Double Data associated with that plan" in body:
        switching = " Switching between eligible plans gives the bonus of the new plan."
    return rules, dict(new_activation_from=first.isoformat(), through=last.isoformat(),
                       warning=None if first <= today <= last else "Outside activation period. Current bonus unknown.",
                       terms="Only marked plans. Bonus goes to rollover. Activation counts first, then consecutive "
                             "eligible recharges within 24 hours of expiry. Downgrading loses rollover. "
                             "Moving to an ineligible plan ends the bonus even if switching back." + switching)


def parse(page, today, details=None):
    page = visible_html(page, prices=True)
    unstruck_prices(page)
    if "</html>" not in page or PAGING.search(page):
        raise ValueError("Incomplete plan directory")
    page = re.sub(r"<!--.*?-->|<(script|style)\b[^>]*>.*?</\1>", "", page, flags=re.S)
    canonical = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    if canonical and canonical != [URL]:
        raise ValueError("Wrong plan directory")
    blocks = page.split('<div class="data_plan_box_wp">')
    if len(blocks) != page.count('class="data_plan_name_price"') + 1:
        raise ValueError("Plan count mismatch")
    groups = destinations(page)
    rows, skipped = [], []
    link = r'href="/products/(\d+)-5g-(mobile|family)-plan"'
    seen = set()
    for block in blocks[1:]:
        identities = set(re.findall(link, block))
        if len(identities) != 1 or seen.intersection(identities):
            raise ValueError("Missing, ambiguous or duplicate plan links")
        price, kind = next(iter(identities))
        title = re.search(r"\$(\d+) \$(\d+) 5G (Mobile|Family) Plan", text(block))
        if title and (title[1] != price or title[2] != price or title[3].lower() != kind):
            raise ValueError("Conflicting plan title and product link")
        seen.update(identities)
        try:
            rows.append(read_card(block, groups))
        except ValueError:
            skipped.append(dict(price_aud=int(price), plan=kind.title()))
        if "Data Plans 365 day expiry" in text(block):
            break
    else:
        raise ValueError("Missing end of 30-day plans")
    if not rows or seen != set(re.findall(link, page)):
        raise ValueError("No verifiable plans or plan links disagree with cards")
    rules, offer = conditions(text(page), rows, today, skipped)
    if details is not None:
        details.update(skipped=skipped, skipped_count=len(skipped), international_destinations=groups)
    return rows, rules, offer


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--price", type=price_aud, help="published 30-day price in whole AUD")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.price is not None and args.price <= 0:
            raise Invalid("Enter a positive price or omit --price")
        zone = ZoneInfo("Australia/Sydney")
        page = fetch_text(URL)
        details = {}
        rows, rules, offer = parse(page, datetime.now(zone).date(), details)
        matches = [r for r in rows if not args.price or args.price == r["price_aud"]]
        if not matches:
            if any(r["price_aud"] == args.price for r in details["skipped"]):
                raise ValueError(f"Cannot verify the ${args.price} plan card")
            raise Invalid("Unknown price. Omit --price to list the published prices.")
    except (ValueError, nzfetch.FetchError, ZoneInfoNotFoundError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        message = ("Network error. Check the site and try again" if code in (4, 5) else "Plan data unknown") + f": {exc}"
        if code == 3:
            message = "Sydney time zone unavailable. Configure IANA time zone data for Australia/Sydney."
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(total=len(rows) + details["skipped_count"], returned=len(matches), paging_complete=True, scope=SCOPE,
                updated=None, rollover=rules, double_data=offer, **details)
    if args.json:
        print(json.dumps(result_envelope(matches, meta), ensure_ascii=False))
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"], LICENCE)
        print(len(matches), "of", meta["total"], SCOPE)
        if details["skipped"]:
            print("Skipped", details["skipped_count"], ", ".join(
                "${price_aud} {plan}".format(**item) for item in details["skipped"]))
        for key, names in (details["international_destinations"] or {}).items():
            print(key.replace("_", " "), "|", ", ".join(names))
        for plan, rule in rules.items():
            print(plan, rule)
        if offer:
            print("Double Data for new activations", offer["new_activation_from"], "through", offer["through"],
                  offer["terms"], offer["warning"] or "")
        for row in matches:
            print(row["plan"], "AUD", row["price_aud"], "for", row["expiry_days"], "days")
            for key, value in row.items():
                if value is not None and key not in ("plan", "price_aud", "expiry_days"):
                    print(" ", key, value)
            if row["bonus_gb"] is None:
                print("  No bonus shown")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
