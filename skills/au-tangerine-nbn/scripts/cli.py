#!/usr/bin/env python3
"""Read Tangerine NBN comparison speeds and publicly priced cards."""
import html, re, unicodedata
import argparse
from collections import Counter
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from decimal import Decimal
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import unstruck_prices, visible_html


HOST = "www.tangerine.com.au"
URL = f"https://{HOST}/nbn/nbn-broadband"
OWNER = "Tangerine Telecom"
LICENCE = OWNER + ". No open licence identified."
NOTE = ("Partial pre-address pricing. Page update, availability and actual speeds unknown. "
        "Speeds in Mbps down/up, typical period 7–11pm, time zone unspecified. "
        "Monthly AUD service prices only. No bundling, hardware, setup or points included.")
SPEED = r"([0-9]+(?:\.[0-9]+)?)Mbps"
DATE = r"(\d\d/\d\d/\d\d)"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or actual.query):
        raise ValueError("Redirect changed the requested page or parameters")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def comparison(page, skipped):
    table, = re.findall(r'<table class="table mt-4 table_size"[^>]*>(.*?)</table>', page, re.S)
    rows = [[text(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", r, re.S)]
            for r in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)]
    if (len(rows) != 4 or len({len(r) for r in rows}) != 1 or len(rows[0]) < 2
            or table.count("<td") != len(rows) * len(rows[0])
            or [r[0] for r in rows] != ["Plan name", "nbn® speed tier*",
                                       "Typical busy speeds^ download (↓) & upload (↑)", "Great for"]
            or "** Available on FTTP and HFC connections only." not in text(page)
            or "Typical busy speeds are measured between 7-11pm" not in text(page)):
        raise ValueError("Incomplete comparison table or changed speed conditions")
    entries = {}
    counts = Counter(plain(label.removesuffix("**")) for label in rows[0][1:])
    for pos, (label, tier, busy) in enumerate(zip(*(r[1:] for r in rows[:3])), 1):
        name = label.removesuffix("**").strip()
        speeds = re.fullmatch(SPEED + " ↓ " + SPEED + " ↑", busy)
        if (not plain(name) or "*" in name or "\ufffd" in name or counts[plain(name)] != 1
                or not re.fullmatch(r"\d+/\d+", tier) or not speeds):
            skipped.append(name or f"plan column {pos}")
            continue
        entries[plain(name)] = dict(plan=name, tier=tier, typical_down=speeds[1], typical_up=speeds[2],
                                    restriction="FTTP and HFC only" if label.endswith("**") else None,
                                    card=None, warnings=["No public price card in this view. Price unknown."])
    if not entries:
        raise ValueError("No verifiable plan columns")
    return entries


def card_data(block, name, today):
    unstruck_prices(block)
    body = text(block)
    (down, up), = re.findall(SPEED + " Download /" + SPEED + r" Upload Typical Evening Speed \(7-11pm\)", body)
    if "UNLIMITED DATA NO LOCK-IN CONTRACT FREE STANDARD CONNECTION" not in body:
        raise ValueError("Unexpected card conditions")
    cis, = re.findall(r'href="(https://www\.tangerine\.com\.au/unlimitednbncis)"', block)
    facts, = re.findall(r'href="(https://www\.tangerine\.com\.au/unlimitednbnkfs)"', block)
    (first, last), = re.findall(r'Typical evening speeds based on customer test results on eero devices between '
                                r'(\d\d/\d\d/\d{4}) to (\d\d/\d\d/\d{4})', block)
    if not datetime.strptime(first, "%d/%m/%Y").date() <= datetime.strptime(last, "%d/%m/%Y").date() <= today:
        raise ValueError("Invalid speed sample period")
    (dollars, cents, details), = re.findall(r"\$(\d+) ?\.(\d{2})/mth (For .*?ongoing\^|New Low Price!)", body, re.I)
    price = dollars + "." + cents
    card = dict(typical_down=down, typical_up=up, speed_sample_start=first, speed_sample_end=last,
                price_monthly=price, intro_monthly=None, intro_months=None, offer=None, terms=None,
                features="Unlimited data, no lock-in contract, free standard connection",
                information_summary=cis, key_facts=facts)
    warnings = []
    if details == "New Low Price!":
        if "New Recommended Retail Price" not in block or "NEW CUSTOMER DISCOUNT" in body:
            raise ValueError("Ambiguous pricing")
        warnings.append("Card shows a single price. Any separate new customer discount unknown.")
    else:
        promotion = re.fullmatch(r"For ([1-9]\d*) months, then \$(\d+\.\d{2}) ongoing\^", details)
        offer, = re.findall(r'title="(Sign up to [^"]+)"', block)
        terms, = re.findall(r'href="(https://www\.tangerine\.com\.au/[a-zA-Z0-9_-]+)"[^>]*>\s*\^.*?T&(?:amp;)?Cs', block, re.S)
        dates = re.fullmatch("Sign up to a " + re.escape(name) + " plan between " + DATE + " and " + DATE
                             + r" and get \$(\d+(?:\.\d{2})?)/mth off RRP for (\d+)mths\. "
                             + r"Available on 1 nbn plan per account\. T&Cs apply\^", text(offer))
        if (not promotion or not dates or "NEW CUSTOMER DISCOUNT" not in body or dates[4] != promotion[1]
                or Decimal(promotion[2]) - Decimal(price) != Decimal(dates[3])):
            raise ValueError("Missing or inconsistent new customer terms")
        start, end = [datetime.strptime(d, "%d/%m/%y").date() for d in dates.groups()[:2]]
        if end < start:
            raise ValueError("Offer dates out of order")
        if not start <= today <= end:
            warnings.append("Outside advertised signup dates. Current offer unknown.")
        card.update(price_monthly=promotion[2], intro_monthly=price, intro_months=promotion[1],
                    signup_start=dates[1], signup_end=dates[2],
                    offer="New customer discount. " + text(offer), terms=terms)
    return card, warnings


def parse(page, today, info=None):
    modal = r'^<div id="check_nbn_plan_suits" class="modal-sections" style="display: none; ">$'
    page = visible_html(page, prices=True, retain_hidden=modal)
    if "</html>" not in page or 'rel="next"' in page:
        raise ValueError("Incomplete plan page")
    page = re.sub(r"<!--.*?-->|<(script|style)\b[^>]*>.*?</\1>", "", page, flags=re.S)
    skipped = []
    entries = comparison(page, skipped)
    total = len(entries) + len(skipped)
    # A shorter plan name can be the suffix of another plan's headline.
    headlines = [text(section) for section in re.split(r"<h2\b[^>]*>", visible_html(page), flags=re.I)
                 if not re.search(r"<(?:s|strike|del)\b", section, re.I)]
    (count, area), = re.findall(r'vff-plans--(\d+) " id="tech-wise-speed">(.*?)Add a router', page, re.S)
    blocks = re.split(r'<div class="btn plan-btn[^"]*"\s+id="\d+_speed_active">', area)[1:]
    if not blocks or len(blocks) != int(count) or area.count('class="btn plan-btn') != len(blocks):
        raise ValueError("Card count mismatch")
    cards = {}
    for block in blocks:
        names = re.findall(r'<h3 class="mb1 text-left">([^<]+)</h3>', block)
        name = text(names[0]) if len(names) == 1 else ""
        cards.setdefault(plain(name), []).append((name, block))
    priced = 0
    for key, group in cards.items():
        name, block = group[0]
        if key not in entries:
            if key not in map(plain, skipped):
                skipped.extend(f"{n or 'unidentified'} price card" for n, _ in group)
            continue
        row = entries[key]
        try:
            if len(group) != 1 or "\ufffd" in block:
                raise ValueError("Repeated or damaged card")
            card, warnings = card_data(block, name, today)
        except ValueError:
            skipped.extend(f"{n} price card" for n, _ in group)
            row["warnings"] = ["Price card could not be verified. Price unknown."]
            continue
        if card["intro_monthly"]:
            banner = (f"{name} NBN just ${card['intro_monthly']}/mth for {card['intro_months']} months "
                      f"Then ${card['price_monthly']}/mth ongoing.^ ^New services only. Offer ends {card['signup_end']}.")
            if any(section.startswith(banner) for section in headlines):
                card["banner_condition"] = "New services only."
        if any(card[k] != row[k] for k in ("typical_down", "typical_up")):
            warnings.append("Card and comparison speeds disagree. Report both.")
        row.update(card=card, warnings=warnings)
        priced += 1
    if not priced:
        raise ValueError("No verifiable price cards")
    if info is not None:
        info.update(total=total, skipped=skipped, skipped_count=len(skipped), partial=bool(skipped))
    return list(entries.values()), priced


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--plan", help="exact plan name or speed tier such as 100/40")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.plan is not None and not plain(args.plan):
            raise Invalid("Enter a plan or omit --plan")
        zone = ZoneInfo("Australia/Sydney")
        page = fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=1_500_000)
        info = {}
        rows, priced = parse(page, datetime.now(zone).date(), info)
        query = plain(args.plan)
        # Name folding would erase a minus sign or split digits in a tier.
        raw = unicodedata.normalize("NFKC", args.plan or "").strip().strip("\"'“”‘’").strip()
        speeds = re.fullmatch(r"([0-9]+)\s*/\s*([0-9]+)", raw)
        tier = "/".join(speeds.groups()) if speeds else None
        matches = [r for r in rows if not query or query == plain(r["plan"]) or tier == r["tier"]]
        if not matches:
            if info["total"] != len(rows):
                raise ValueError("Cannot verify a match in the incomplete comparison")
            raise Invalid("Unknown plan. Omit --plan to list the published names.")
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
    meta.update(info, returned=len(matches), priced_in_directory=priced, paging_complete=True,
                warning=NOTE, coverage="partial", updated=None)
    if args.json:
        print(json.dumps(result_envelope(matches, meta), ensure_ascii=False))
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"], LICENCE)
        print(len(matches), "of", meta["total"], "comparison plans,", priced, "verified prices")
        if meta["skipped_count"]:
            print("Skipped", meta["skipped_count"], *meta["skipped"], sep=" • ")
        print(NOTE)
        for row in matches:
            print(row["plan"], "tier", row["tier"], "typical", row["typical_down"], "/", row["typical_up"],
                  row["restriction"] or "")
            if row["card"]:
                for k, v in row["card"].items():
                    if v is not None:
                        print(" ", k, v)
            for warning in row["warnings"]:
                print(warning)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
