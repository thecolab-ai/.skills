#!/usr/bin/env python3
"""Canonical Python CLI for nz-kogan-mobile."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://koganmobile.co.nz/"
PUBLISHER = "Kogan Mobile NZ"
LICENCE = "personal non-commercial viewing only"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


NOTICE = ("Personal use. Full prepay price in NZD. No price update date. Stock, eligibility, "
          "GST treatment and legacy renewals unknown. Discounts can end early or be extended. "
          "Data stops when exhausted. Annual data can be upfront or in monthly allocations.")
DURATIONS = {"monthly": "Monthly", "365": "365 Days"}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def term_name(value):
    term = plain(value)
    return "365" if term in ("365 days", "365 day") else term


def plan_conditions(page):
    visible = text(page)
    notes = []
    if "full amount of each Plan must be paid upon activation, renewal or purchase of a voucher" in visible:
        notes.append("Full payment at activation, renewal or voucher purchase.")
    if ("Unlimited refers to calls and texts to standard New Zealand and Australian numbers, "
            "landlines and mobiles, placed while in New Zealand" in visible):
        notes.append("Unlimited standard calls and texts from NZ to NZ and Australian landlines and mobiles.")
    if ("Unused data expires on next renewal, the next monthly data allocation date "
            "or expiry date of the renewal, whichever is earlier" in visible):
        notes.append("Unused data expires at the earliest of renewal, next allocation or plan expiry.")
    return notes


def local_time(value):
    clock, zone, day = value.split()
    stamp = datetime.strptime(day + " " + clock, "%d/%m/%Y %I:%M%p").replace(tzinfo=NZ)
    require(stamp.tzname() == zone, "Offer time zone disagrees with NZ clock")
    return stamp


def offer(paragraphs, name, term, off, now):
    label = name.upper() + (" monthly" if term == "monthly" else " 365 Day")
    note, = [s for s in paragraphs if "prepay " + label in s and "purchased before" in s]
    discounts = re.findall(r"\b(\d+(?:\.\d+)?)% OFF\b", note)
    require(set(discounts) == {off} and "new and existing" in note and "unless sold out" in note,
            "Offer eligibility or discount changed")
    if term == "monthly":
        require("up to two years" in note and "discount will no longer apply" in note
                and "change plans" in note and "cancel auto-renew" in note, "Unknown monthly renewal terms")
        renewal = "Discount for up to two years with uninterrupted auto-renewal on the same plan."
    else:
        require("After 365 days" in note and "automatically recharge at the regular price" in note,
                "Unknown annual renewal terms")
        renewal = "Automatic renewal at regular price after 365 days."
    clock = r"([0-9]{1,2}:\d{2}[AP]M NZ(?:D|S)T (?:on )?\d{2}/\d{2}/\d{4})"
    cutoff, = re.findall("purchased before " + clock, note)
    expiry, = re.findall("Vouchers expire at " + clock, note)
    cutoff, expiry = [local_time(s.replace(" on ", " ")) for s in (cutoff, expiry)]
    require(cutoff <= expiry, "Inconsistent promotion dates")
    audience = "New and existing customers buying a discounted plan"
    if now >= cutoff:
        audience = "Expired for new purchases. Historical price only. " + audience
    deal = dict(discount_percent=int(off), buy_before=cutoff.isoformat(), voucher_expiry=expiry.isoformat(),
                renewal=renewal, audience=audience)
    if "Vouchers do not stack" in note:
        deal["vouchers_stack"] = False
    return deal


def plan(card, term, paragraphs, now):
    line = text(card)
    monthly = term == "monthly"
    head = re.match(r"^(Standard|Big|Bigger|Biggest) (?:(\d{1,2})% OFF [~+^] )?"
                    r"(\d+(?:\.\d+)?) GB (/month|Total data) 2 \$ (\d+(?:\.\d{2})?) "
                    r"(for monthly prepay\.? )?(?:Was \$(\d+(?:\.\d{2})?) )?Unlimited standard calls", line)
    require(head, "Unknown prepay card format")
    name, discount, gb, period, amount, billing, was = head.groups()
    require(bool(billing) == monthly and period == ("/month" if monthly else "Total data"),
            "Unexpected plan period")
    require(float(gb) > 0 and float(amount) > 0 and bool(was) == bool(discount), "Missing price or allowance")
    row = dict(name=name, period=DURATIONS[term], price_nzd=float(amount), data_gb_for_period=float(gb))
    if not monthly:
        allocation, = re.findall(r" (\d+(?:\.\d+)?)GB data per month 2", line)
        require(float(allocation) > 0, "Invalid monthly allocation")
        row["advertised_monthly_gb_option"] = float(allocation)
        equivalents = re.findall(r"equivalent to \$(\d+(?:\.\d{2})?) per month\b", line)
        if len(equivalents) == 1 and float(equivalents[0]) > 0:
            row["advertised_monthly_equivalent_nzd"] = float(equivalents[0])
    if discount:
        require(float(was) > float(amount) and int(discount) > 0, "Invalid prior price or discount")
        row["was_nzd"] = float(was)
        row["offer"] = offer(paragraphs, name, term, discount, now)
    return row


class PagingGuard(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if any(k == "rel" and v and "next" in v.casefold().split() for k, v in attrs):
            raise ValueError("Unexpected pagination")


def visible_markup(page):
    return re.sub(r"(?is)<(script|style)\b.*?</\1>|<!--.*?-->", "", page)


def parse(page, now):
    guard = PagingGuard()
    guard.feed(page)
    guard.close()
    require("</html>" in page and "All prices are in NZD" in page
            and "same date each calendar month" in page and "all your data up front or in monthly increments" in page
            and "Once included data is exhausted, data access is suspended" in page, "Missing prepay conditions")
    paragraphs = [text(s) for s in re.findall(r"<p\b[^>]*>(.*?)</p>", page, re.S)]
    blocks = re.split(r'<div data-duration="([^"]+)"[^>]*>', page)[1:]
    require(blocks[::2] in (["Monthly", "365 Days"], ["Monthly", "365 Days", "Hot deals"]),
            "Changed plan tabs")
    rows, skipped = [], []
    for term, block in zip(DURATIONS, blocks[1::2]):
        section = block.split('<h3 class="ui header">')[0]
        cards = re.split(r"<h3\b[^>]*>", section)[1:]
        names = ["Big", "Bigger", "Biggest"] + (["Standard"] if term == "monthly" else [])
        require(len(cards) == len(names) and section.count("</h3>") == len(cards),
                "Changed or missing plan cards")
        # A discount badge may sit inside the heading or immediately after it.
        labels = [re.sub(r" \d{1,2}% OFF [~+^]$", "", text(card.split("</h3>", 1)[0])) for card in cards]
        for i, (label, card) in enumerate(zip(labels, cards), 1):
            try:
                require(label in names and labels.count(label) == 1, "Unknown or duplicate plan")
                require(card.count("Buy now") == 1, "Incomplete plan")
                rows.append(plan(card.split("Buy now", 1)[0], term, paragraphs, now))
            except ValueError:
                skipped.append(f"{DURATIONS[term]} card {i} ({label[:50] or 'unnamed'})")
    require(rows, "No verifiable plans")
    return rows, skipped


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, timeout=15, max_bytes=1_500_000, allowed_hosts={"koganmobile.co.nz"},
        expect_json=False)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != "https" or received.hostname != requested.hostname
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or received.query):
        raise ValueError("Redirect changed the requested source page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("--term", choices=DURATIONS, type=term_name)
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        page = visible_markup(fetch_page(SOURCE_URL))
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        rows, skipped = parse(page, datetime.now(NZ))
        total = len(rows) + len(skipped)
        if args.term:
            rows = [r for r in rows if r["period"] == DURATIONS[args.term]]
            require(rows, f"Cannot verify requested term. Skipped {len(skipped)}: " + ", ".join(skipped))
        meta.update(timezone="Pacific/Auckland", total=total, returned=len(rows), price_date=None,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    plan_conditions=plan_conditions(page),
                    paging_complete=True, notice=NOTICE)
        if any(r.get("offer", {}).get("audience", "").startswith("Expired") for r in rows):
            meta["notice"] += " Expired discounts are historical. Current prices for those plans unknown."
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify prepay plans: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(PUBLISHER, LICENCE, f"{meta['returned']}/{meta['total']} plans")
        print(meta["notice"])
        for condition in meta["plan_conditions"]:
            print(condition)
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            print(row["name"], row["period"], row["price_nzd"], "NZD", row["data_gb_for_period"], "GB")
            if "advertised_monthly_gb_option" in row:
                print("  Monthly option", row["advertised_monthly_gb_option"], "GB/month")
            if "advertised_monthly_equivalent_nzd" in row:
                print(f"  Advertised equivalent NZD {row['advertised_monthly_equivalent_nzd']:.2f}/month")
            if "offer" in row:
                deal = row["offer"]
                print("  Was NZD", row["was_nzd"], deal["audience"], deal["renewal"])
                print("  Buy before", deal["buy_before"], "voucher expires", deal["voucher_expiry"])
                if deal.get("vouchers_stack") is False:
                    print("  Vouchers cannot be stacked.")
        print(SOURCE_URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
