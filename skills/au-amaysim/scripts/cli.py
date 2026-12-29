#!/usr/bin/env python3
"""Read advertised Australian amaysim prepaid SIM plans."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.amaysim.com.au"
URL = f"https://{HOST}/sim-plans"
OWNER = "amaysim Mobile Pty Ltd"
WARNING = ("Advertised cards only. Price update date and offer availability unknown. "
           "Offer end dates may omit year and time zone. Check terms before quoting a discount.")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def plan_kind(value):
    value = re.sub("[\"'\x60´ʻʼ‘-‟′-‶＇]", "", html.unescape(value))
    value = unicodedata.normalize("NFKD", value)
    value = "".join(c for c in value if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-‐-―−]", " ", value).casefold().split()).removesuffix(" only")


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or repeated plan field")
    return matches[0]


def plan(card):
    markers = ("data-plan-id=", "data-base-price=", "data-base-data=", "data-mp-price>", "data-mp-data>")
    if "\ufffd" in card or any(card.count(marker) != 1 for marker in markers):
        raise ValueError("Damaged card or ambiguous plan fields")
    key, price, gb = one(r'data-plan-id="(\d+)" data-base-price="([1-9]\d*)" data-base-data="([1-9]\d*)"', card)
    shown_price = one(r'\$<span data-mp-price>([1-9]\d*)</span>', card)
    shown_gb = one(r'<span data-mp-data>([1-9]\d*)</span>GB', card)
    days = one(r'^([1-9]\d*) day renewal$', clean(one(r'class="product-card-renewal">(.*?)</div>', card)))

    def field(name):
        return clean(one(r'data-mp-' + name + r'>([^<]*)<', card))

    terms = field("terms")
    flag = field("flag")
    if field("data-sub") or field("price-sub"):
        raise ValueError("Unexpected additional promotion conditions")
    data_period, price_period = field("data-sub2"), field("price-sub2")
    if (bool(price_period) != (shown_price != price) or bool(data_period) != (shown_gb != gb)
            or bool(terms) != bool(price_period or data_period) or bool(terms) != bool(flag)):
        raise ValueError("Inconsistent offer duration or missing conditions")
    if terms and (not terms.startswith(f"Ongoing is ${price} for {gb}GB/{days} days. Ends ")
                  or "New online services only." not in terms):
        raise ValueError("Ongoing plan and terms disagree")
    listing = one(r'<ul class="product-card-inclusions">(.*?)</ul>', card)
    items = [clean(item) for item in re.findall(r'<li>(.*?)</li>', listing, re.S)]
    if not all(items) or len(items) != listing.count("<li") or items[-1:] != ["Critical Information Summary"]:
        raise ValueError("Incomplete inclusions")
    cap = one(r"max ([1-9]\d*)Mbps\b", clean(listing))
    data_only = "Data only plans" in items
    if data_only == ("Unlimited std national talk & text" in items):
        raise ValueError("Cannot identify plan type")
    activation = None
    if "Activate by" in terms:
        deadline = one(r"Activate by (\d+/\d+/\d+)\b", terms)
        activation = datetime.strptime(deadline, "%d/%m/%Y").date().isoformat()

    def card_link(label, pattern):
        links = [path for path, body in re.findall(r'<a\b[^>]*\shref="([^"]+)"[^>]*>(.*?)</a>', card, re.S)
                 if clean(body) == label and re.fullmatch(pattern, path)]
        return "https://" + HOST + links[0] if len(links) == 1 else None

    return dict(plan_id=key, kind="data" if data_only else "mobile", renewal_days=int(days),
                ongoing_aud=int(price), ongoing_gb=int(gb), advertised_aud=int(shown_price),
                advertised_gb=int(shown_gb), price_duration=price_period or None,
                data_duration=data_period or None, offer=flag or None, conditions=terms or None,
                max_mbps=int(cap), inclusions=items[:-1], activate_by=activation,
                plan_url=card_link("View plan info", r"/sim-plans/[\w-]+/[\w-]+"),
                summary_url=card_link("Critical Information Summary", r"/terms-policies/critical-information-summaries#[\w-]+"))


def parse(page, skipped=None):
    page = visible_html(page)
    if skipped is None:
        skipped = []
    pattern = re.compile(r'<article class="product-card product-card-plan [^>]+>.*?</article>', re.S)
    cards = pattern.findall(page)
    shared = pattern.sub("", page)
    if ("</html>" not in page or "\ufffd" in shared or re.search(r'rel=["\x27]next', page)
            or not cards or page.count("product-card-plan") != len(cards)
            or "data-plan-id=" in shared or "data-mp-price>" in shared):
        raise ValueError("Missing, incomplete or paged plan listing")
    conditions = clean(one(r'<p>(New online services only\. All for use in Australia\..*?)</p>', page))
    modified = one(r'"repo:modifyDate":"([^"]+)","xdm:text":"<p>New online services only\. All for use',
                   html.unescape(page))
    changed = datetime.strptime(modified, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if changed > datetime.now(timezone.utc):
        raise ValueError("Future conditions timestamp")
    # Repeated cards are one plan. Withhold the whole ID if its copies disagree.
    groups = {}
    for pos, card in enumerate(cards, 1):
        match = re.search(r'data-plan-id="(\d+)"', card)
        key = match[1] if match else f"card {pos}"
        groups.setdefault(key, []).append((pos, card))
    plans = []
    for key, copies in groups.items():
        try:
            rows = [plan(card) for _, card in copies]
            if any(row != rows[0] for row in rows):
                raise ValueError("Conflicting repeated plan")
            plans.append(rows[0])
        except ValueError as exc:
            skipped.append(dict(plan_id=key, positions=[pos for pos, _ in copies], reason=str(exc)))
    if not plans:
        raise ValueError("No verifiable plans")
    if not skipped and {r["kind"] for r in plans} != {"mobile", "data"}:
        raise ValueError("Missing plan category")
    return plans, conditions, modified


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--kind", type=plan_kind, choices=("mobile", "data"))
    parser.add_argument("--days", type=int, help="exact renewal period in days")
    parser.add_argument("--json", action="store_true")

    skipped = []

    def fail(code, message, retry=None):
        meta = provenance(URL, OWNER)
        if skipped:
            meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(message, file=sys.stderr)
            if skipped:
                print("Skipped", len(skipped), skipped, file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        if args.days is not None and args.days <= 0:
            raise ValueError("Use a positive renewal period in days")
    except ValueError as exc:
        return fail(2, str(exc))

    try:
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=12, max_bytes=900000)
        if final.rstrip("/") != URL.rstrip("/"):
            raise ValueError("Redirected to a different page")
        page = raw.decode("utf-8", "replace")
        rows, terms, modified = parse(page, skipped)
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except ValueError as exc:
        return fail(6, f"Cannot verify SIM plan cards: {exc}")
    selected = [r for r in rows if (not args.kind or r["kind"] == args.kind)
                and (not args.days or args.days == r["renewal_days"])]
    if not selected:
        if skipped:
            return fail(6, "No verified match on an incomplete plan listing")
        return fail(2, "No listed plan matches this category and renewal period")
    today = datetime.now(timezone.utc).date().isoformat()
    expired = [r["plan_id"] for r in selected if r["activate_by"] and r["activate_by"] < today]
    warning = WARNING
    if expired:
        warning = f"Activation deadline passed for {len(expired)} listed offers (plan IDs {expired}). " + warning
    meta = provenance(URL, OWNER, latest_data=modified, licence=f"© {OWNER}. All rights reserved.")
    meta.update(total=len(rows) + len(skipped), returned=len(selected), paging_complete=True, conditions=terms,
                skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                date_basis="General conditions text modified (UTC)", warning=warning)
    if args.json:
        print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
    else:
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']} | {len(selected)}/{meta['total']} plans")
        if skipped:
            print("Partial listing. Skipped", len(skipped), skipped)
        print(meta["date_basis"], modified)
        print(terms)
        print(warning)
        for r in selected:
            print(f"{r['plan_id']} {r['kind']} | {r['renewal_days']} days | "
                  f"ongoing AUD {r['ongoing_aud']} for {r['ongoing_gb']} GB")
            if r["offer"]:
                print(" ", r["offer"], "|", r["conditions"])
            if r["price_duration"]:
                print(f"  AUD {r['advertised_aud']} ({r['price_duration']})")
            if r["data_duration"]:
                print(f"  {r['advertised_gb']} GB ({r['data_duration']})")
            print(" ", " | ".join(r["inclusions"]))
            if r["plan_url"]:
                print("  Plan info", r["plan_url"])
            if r["summary_url"]:
                print("  Critical Information Summary", r["summary_url"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
