#!/usr/bin/env python3
"""Read Skinny New Zealand's public prepay mobile plan cards."""
import argparse
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://www.skinny.co.nz/pricing/plans"
LICENCE = "© Skinny. No open licence identified."
PERIODS = {
    "weekly": ("7-day", "7day", "7 days"),
    "28days": ("4-week", "28day", "28 days"),
    "1year": ("52-week", "1year", "28 days"),
}
NOTICE = ("NZD per pack as advertised. Effective dates, promotion validity and eligibility unknown. "
          "Check offer terms before relying on any badge or bonus. Standard NZ use and fair use limits apply.")
CARD = r'<div class="combo_block combo_block__switching product_list_product\s+combo_block__(\w+)" id="(\d+)_BundleComboBlock"'

# The rel attribute can contain several space-separated link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])""", re.I)


def option(value):
    """Normalise typography in command choices without changing source text."""
    value = unicodedata.normalize("NFKD", html.unescape(value))
    value = "".join(c for c in value if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    value = re.sub(r"""["'`ʻʼ‘-‟′-‶＇]""", "", value.casefold())
    return "-".join(re.sub("[-‐-―−]", " ", value).split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def single(pattern, raw):
    matches = re.findall(pattern, raw, re.S)
    require(len(matches) == 1, "Missing or ambiguous plan field")
    return text(matches[0])


def read_card(kind, raw):
    period, suffix, renewal = PERIODS[kind]
    block, footer = raw.split('<div class="combo_block_footer"')
    amount = single(r'<span class="amount_normal_wide">(.*?)</span>', block)
    price = re.fullmatch(r"\$\s*([1-9][0-9]*(?:\.[0-9]{2})?)", amount)
    require(price and footer.startswith(f' id="plancards.${price[1]}.{suffix}plan">'), "Inconsistent pack price")
    if kind == "1year":
        require(single(r'<p class="ltp-combo-block-selected-subtitle-2">(.*?)</p>', block)
                == "Renews every 28 days:", "Unknown annual allocation period")
    else:
        require(single(r'<span\s+class="combo_block_period [^"]+">(.*?)</span>', block) == period,
                "Unexpected billing period")
    badge = None
    if "most_popular" in block:
        badge = single(r'<div class="most_popular [^"]+"[^>]*>(.*?)</div>', block)
        require(badge, "Empty offer badge")
    items = re.findall(r'<div class="combo_block_item">(.*?)</div>', block, re.S)
    require(len(items) == block.count('class="combo_block_detail_title"') and len(items) in (4, 5),
            "Changed number of plan benefits")
    details = []
    bonus = None
    for item in items:
        title = single(r'<p class="combo_block_detail_title">(.*?)</p>', item)
        note = ""
        if "combo_block_detail_subtitle" in item:
            note = single(r'<p class="combo_block_detail_subtitle">(.*?)</p>', item)
            require(note, "Empty benefit qualifier")
        if note.startswith("+"):
            require(not details and badge and "Data" in note.title(), "Ambiguous bonus")
            bonus, note = note, ""
        details.append((title, note))
    base, minutes, texts, extra = details[0], *details[-3:]
    require(re.fullmatch(r"(?:[1-9]\d*(?:\.\d+)?[MG]B (?:NZ|Rollover)|Unlimited NZ) Data", base[0])
            and (not base[1] or "max speeds" in base[1]), "Unrecognised included data")
    require(re.fullmatch(r"(?:[1-9]\d*|Unlimited) Minutes", minutes[0]) and minutes[1] == "to NZ and AU"
            and texts == ("Unlimited Texts", "to NZ and AU"), "Unrecognised calls or texts")
    require(extra in (("Free Voicemail", ""), ("Unlimited Skinny Mins", "for Skinny to Skinny calling")),
            "Unrecognised additional benefit")
    if len(details) == 5:
        require(details[1][0] == "Endless NZ Data" and "reduced speeds" in details[1][1],
                "Missing speed qualification")
    heading = single(r'<div class="combo-block-header"[^>]*>(.*?)</div>', block)
    if kind == "1year":
        annual = re.fullmatch(r"([1-9]\d*)GB (Endless|Rollover) Data", heading)
        require(annual and ((annual[2] == "Endless" and len(details) == 5)
                            or (annual[2] == "Rollover" and "Rollover" in base[0] and len(details) == 4)),
                "Inconsistent annual pack type")
        # Compare base data in decimal MB, excluding separately advertised bonuses.
        allocation = re.match(r"([1-9]\d*(?:\.\d+)?)([MG]B) ", base[0])
        require(allocation, "Missing annual allocation")
        megabytes = Decimal(allocation[1]) * (1000 if allocation[2] == "GB" else 1)
        require(int(annual[1]) * 1000 == 13 * megabytes, "Annual allowance differs from 13 allocations")
    else:
        if heading == "Endless Data":
            require(len(details) == 5, "Missing endless data")
        else:
            require(len(details) == 4 and heading == base[0].replace(" NZ ", " "), "Inconsistent data allowance")
    if base[0] == "Unlimited NZ Data":
        require("Fair Use" in base[1], "Missing fair use qualification")
    require(("Double Data" not in (badge or "")) or bonus, "Missing bonus data condition")
    return dict(period=period, price_nzd=price[1], allocation_period=renewal, heading=heading,
                inclusions=[" ".join(pair).strip() for pair in details], badge=badge, bonus=bonus)


def parse(page):
    require(page.count("</html>") == 1 and not NEXT_LINK.search(page),
            "Incomplete or paginated page")
    require("52-week plans are an upfront purchase of 13 packs that renew every 28 days" in text(page),
            "Changed 52-week conditions")
    require("New mobile customers only. Excludes Skinny direct customers." in text(page),
            "Check changed 4-week customer conditions")
    parts = re.split(CARD, page)[1:]
    count = len(parts) // 3
    require(count == page.count('_BundleComboBlock"') and count >= page.count("data-combo-id=")
            and count >= page.count('class="combo_block_footer"')
            and count >= page.count('class="combo-block-header"'), "Missing plan card")
    require(set(PERIODS) <= set(parts[::3]), "Missing plan period")
    rows, skipped, seen = [], [], set()
    for kind, card_id, raw in zip(parts[::3], parts[1::3], parts[2::3], strict=True):
        try:
            require(kind in PERIODS and card_id not in seen and raw.startswith(f' data-combo-id="{card_id}">'),
                    "Unexpected period or plan ID")
            rows.append(read_card(kind, raw))
            seen.add(card_id)
        except ValueError:
            period = PERIODS[kind][0] if kind in PERIODS else kind
            skipped.append(f"{period} card #{card_id}")
    require(rows, "No verifiable cards")
    return rows, skipped


def add_terms(page, selected, notes):
    body = text(re.sub(r"</?span\b[^>]*>", "", page))
    periods = {r["period"] for r in selected}
    if "52-week" in periods:
        if "existing Skinny credit cannot be used to pay for the plan" in body:
            notes.append("Existing Skinny credit cannot pay for the 52-week pack.")
        if "If you don't choose a plan, you'll be automatically switched to Skinny's standard rates." in body:
            notes.append("Standard rates apply after 52 weeks unless another plan is chosen.")
        if "Double Data on 52-week plan allowances (renews every 28 days) for all of summer" in body:
            notes.append("52-week Double Data is advertised for summer only.")
    if "4-week" in periods:
        rollover = re.search(r"Rollover Data only applies to the included data on the ([\d$, and]+) Plans\.", body)
        if rollover:
            notes.append(f"4-week rollover data list: {rollover[1]}. Entitlement unknown for other rollover labels.")
        offer = re.search(r"Boxing Day offer (Offer ends [^.]{1,60}\. Not available in conjunction with "
                          r"[^.]{1,150}\. Plan stays active with each renewal and expires if not renewed\.)", body)
        if offer:
            notes.append("4-week Boxing Day offer (year unverified): " + offer[1])
        summer = re.search(r"Double Data on eligible \$\d+ and above 4-weekly plans for all of summer\.", body)
        if summer:
            notes.append(summer[0])
    for period, phrase in (("4-week", "4 Weekly Plans will auto-renew every 28 days if you have enough credit"),
                           ("7-day", "Weekly plans auto-renew every 7 days if you have enough credit")):
        if period in periods and phrase in body and "(unless cancelled)" in body.split(phrase, 1)[1][:60]:
            notes.append(f"{period} plans auto-renew with sufficient credit unless cancelled.")

    # Only attach a speed to the pack and allowance identified by the small print.
    weekly = re.search(r"Unlimited data on the \$(\d+) Endless Mobile Plan is for data usage in NZ only\. "
                       r"Hotspotting included\. Speeds will be reduced to a maximum of (\d+(?:\.\d+)?)Mbps "
                       r"once your plan[’']s max speed data allowance of (\d+GB) has been exceeded\.", body)
    four = re.search(r"Endless data on the ([\d$, and]+) Plan is for data usage in NZ only\. Hotspotting included\. "
                     r"Speeds will be reduced to a maximum of (\d+(?:\.\d+)?)Mbps once your plan[’']s full speed "
                     r"data allowance has been exceeded\.", body)
    for row in selected:
        row["reduced_speed_max_mbps"] = None
        if row["heading"] != "Endless Data":
            continue
        if (row["period"] == "7-day" and weekly and row["price_nzd"] == weekly[1]
                and row["inclusions"][0].startswith(weekly[3] + " ")):
            row["reduced_speed_max_mbps"] = float(weekly[2])
        if four and row["period"] == "4-week" and row["price_nzd"] in re.findall(r"\$(\d+)", four[1]):
            row["reduced_speed_max_mbps"] = float(four[2])


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--period", type=option, choices=[v[0] for v in PERIODS.values()])
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Skinny", licence=LICENCE, latest_data=None)
    try:
        args = parser.parse_args(argv)
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.skinny.co.nz"}, timeout=15, max_bytes=500_000)
        if final != URL:
            raise ValueError("Unexpected page redirect")
        page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", raw.decode("utf-8"), flags=re.I | re.S)
        rows, skipped = parse(page)
        selected = [r for r in rows if not args.period or r["period"] == args.period]
        meta = provenance(URL, "Skinny", licence=LICENCE, latest_data=None)
        require(selected, "Cannot verify requested period. Skipped: " + ", ".join(skipped))
        notes = [NOTICE]
        if skipped:
            notes.append(f"Skipped {len(skipped)} unverified cards: {', '.join(skipped)}.")
        if args.period in (None, "52-week"):
            notes.append("52-week price paid upfront for 13 allocations of 28 days each.")
        if args.period in (None, "4-week"):
            notes.append("4-week terms say new mobile customers only and exclude Skinny direct customers. "
                         "Rollover conditions vary. Check the linked terms for limited offers.")
        add_terms(page, selected, notes)
        meta.update(total=len(rows) + len(skipped), skipped=len(skipped), skipped_names=skipped,
                    partial=bool(skipped), returned=len(selected), paging_complete=True, latest_data=None,
                    notes=notes)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Skinny plan cards. {exc}", meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("Skinny", meta["returned"], "of", meta["total"], "plans")
        for note in meta["notes"]:
            print(note)
        for row in data["results"]:
            print(row["period"], "NZD", row["price_nzd"], "|", row["heading"], "| inclusions every", row["allocation_period"],
                  "|", " | ".join(row["inclusions"]))
            if row["reduced_speed_max_mbps"] is not None:
                print("  Reduced speed maximum", row["reduced_speed_max_mbps"], "Mbps")
            if row["badge"]:
                print("  Offer validity unknown |", row["badge"], row["bonus"] or "")
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
