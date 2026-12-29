#!/usr/bin/env python3
"""Read regional quarterly medians in NT Treasury's housing summary."""
import argparse
from calendar import monthrange
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://nteconomy.nt.gov.au/housing"
OWNER = "Northern Territory Department of Treasury and Finance"
LICENCE = "Copyright NT Government. See https://nt.gov.au/page/copyright-disclaimer-and-privacy"
REGIONS = ("Greater Darwin", "Alice Springs", "Katherine", "Tennant Creek")
ACST = timezone(timedelta(hours=9, minutes=30))
NOTE = ("Historical quarterly medians from REINT. Current values unknown. Greater Darwin includes Palmerston. "
        "Small regional sales volumes can make medians volatile. Missing amounts or rent periods are unknown.")
MONEY = r"\$([1-9]\d{0,2}(?:,\d{3})*|[1-9]\d*)"
PRICE = re.compile(rf"(?:the )?median price of houses( and units)? sold was {MONEY}"
                   rf"(?: and {MONEY}, respectively)?\.?")
RENT = re.compile(r"(?:the )?median (weekly )?(house|unit) rents? "
                  r"(?:(?:increased|declined|decreased|fell|rose) by [0-9.]+% to |"
                  rf"(?:was|were|remained) (?:unchanged at )?){MONEY}"
                  r"( per week)?(?:,? (?:however|and|over) [^$]*)?\.?")
COUNT = r"(\d{1,3}(?:,\d{3})*|\d+)"
SALES = re.compile(r"(?:the )?number of (houses|units|houses and units) sold "
                   r"(?:(?:increased|declined|decreased|fell|rose) by \d+(?:\.\d+)?% to |was |were )"
                   rf"{COUNT}(?: and {COUNT}, respectively|(, with no unit sales recorded))?(?: over the year)?\.?")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def amount(text):
    return int(text.replace(",", ""))


def region_medians(region, block):
    listing = re.search(r"<ul>(.*?)</ul>", block, re.S)
    if not listing:
        raise ValueError(f"{region} summary list missing")
    bullets = re.findall(r"<li>(.*?)</li>", listing[1], re.S)
    if not bullets or len(bullets) != listing[1].count("<li"):
        raise ValueError(f"{region} incomplete summary")
    fields = {}
    sales = {}
    for bullet in bullets:
        if re.search(r"<(?:s|strike|del|template)\b|<[^>]*\shidden\b|display\s*:\s*none|line-through", bullet, re.I):
            raise ValueError(f"{region} withdrawn or hidden summary text")
        line = clean(bullet).lower()
        price = PRICE.fullmatch(line)
        rent = RENT.fullmatch(line)
        count = SALES.fullmatch(line)
        if price and "house_sale_aud" not in fields and bool(price[1]) == bool(price[3]):
            fields["house_sale_aud"] = amount(price[2])
            fields["unit_sale_aud"] = amount(price[3]) if price[3] else None
        elif rent and rent[2] + "_rent_aud" not in fields:
            fields[rent[2] + "_rent_aud"] = amount(rent[3])
            fields[rent[2] + "_rent_period"] = "week" if rent[1] or rent[4] else None
        elif count:
            if bool(count[3]) != (count[1] == "houses and units") or (count[4] and count[1] != "houses"):
                raise ValueError(f"{region} ambiguous sales counts")
            values = {"unit_sales" if count[1] == "units" else "house_sales": amount(count[2])}
            if count[3] or count[4]:
                values["unit_sales"] = amount(count[3]) if count[3] else 0
            if sales.keys() & values.keys():
                raise ValueError(f"{region} duplicate sales counts")
            sales.update(values)
        elif "$" in line or "median" in line:
            raise ValueError(f"{region} ambiguous or changed median wording")
    if "house_sale_aud" not in fields or (region in REGIONS[:2] and fields["unit_sale_aud"] is None):
        raise ValueError(f"{region} sale summary incomplete")
    for kind in ("house", "unit"):
        if region != "Tennant Creek" and kind + "_rent_aud" not in fields:
            raise ValueError(f"{region} rent summary incomplete")
        fields.setdefault(kind + "_rent_aud", None)
        fields.setdefault(kind + "_rent_period", None)
        fields[kind + "_sales"] = sales.get(kind + "_sales")
        if fields[kind + "_sales"] == 0 and fields[kind + "_sale_aud"] is not None:
            raise ValueError(f"{region} {kind} median reported with zero sales")
    return fields


def parse(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    updates = re.findall(r'<p class="ntkpi-note">Last updated ([^<]+)</p>', page)
    if (len(updates) != 1 or "</html>" not in page
            or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)
            or re.search(r"service unavailable|unable to load|under maintenance", clean(page), re.I)):
        raise ValueError("Missing or incomplete dated NT housing page")
    updated = datetime.strptime(updates[0], "%d %B %Y").date()
    if updated > today:
        raise ValueError("Future housing page date")
    sections = re.split(r'<h2 id="[^"]+">([^<]+)</h2>', page)
    names = sections[1::2]
    if names[1:6] != [*REGIONS, "Housing finance commitments"] or any(names.count(n) != 1 for n in REGIONS):
        raise ValueError("Housing region headings changed")
    rows = []
    blocks = dict(zip(names, sections[2::2]))
    cards = re.findall(r'<span class="val">\$([0-9 ]+)</span><span class="lbl">([^<]+)</span>', page)
    if len(cards) != 4:
        raise ValueError("Darwin headline figures missing")
    for region in REGIONS:
        block = blocks[region]
        match = re.fullmatch(r"In the (March|June|September|December) quarter (\d{4})(?: the)?:",
                             clean(block.split("<ul>", 1)[0]))
        if not match:
            raise ValueError(f"Unknown reporting period for {region}")
        month = datetime.strptime(match[1] + " " + match[2], "%B %Y").date()
        end = month.replace(day=monthrange(month.year, month.month)[1])
        if end > updated or (rows and rows[0]["quarter_end"] != end.isoformat()):
            raise ValueError("Inconsistent report quarter or publication date")
        row = dict(region=region, quarter_end=end.isoformat())
        try:
            fields = region_medians(region, block)
            if region == "Greater Darwin":
                expected = {"DARWIN MEDIAN HOUSE PRICE": fields["house_sale_aud"],
                            "DARWIN MEDIAN UNIT PRICE": fields["unit_sale_aud"],
                            "DARWIN WEEKLY HOUSE RENT": fields["house_rent_aud"],
                            "DARWIN WEEKLY UNIT RENT": fields["unit_rent_aud"]}
                if {label: int(value.replace(" ", "")) for value, label in cards} != expected:
                    raise ValueError("Greater Darwin headline figures inconsistent with the summary")
            row.update(fields)
        except ValueError as exc:
            row["error"] = str(exc)
        rows.append(row)
    return updated, rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", type=plain, choices=[plain(r) for r in REGIONS] + ["darwin"])
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        body, _, final = nzfetch.fetch_bytes(SOURCE, timeout=15, max_bytes=500000, expect_json=False,
                                             allowed_hosts={"nteconomy.nt.gov.au"})
        if final != SOURCE:
            raise ValueError("Housing source redirected")
        now = datetime.now(ACST)
        updated, rows = parse(body.decode("utf-8"), now.date())
        region = "greater darwin" if args.region == "darwin" else args.region
        skipped = [r["error"] for r in rows if "error" in r]
        found = [r for r in rows if "error" not in r and (not region or plain(r["region"]) == region)]
        meta = provenance(SOURCE, OWNER, licence=LICENCE, latest_data=rows[0]["quarter_end"],
                          retrieved_at=now.isoformat())
        meta.update(latest_data_kind="quarter ending", page_updated=updated.isoformat(), currency="AUD",
                    total_regions=len(rows), matched_regions=len(found), paging_complete=True, note=NOTE)
        if skipped:
            meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
        # A page with neither of its two paired price summaries readable
        # no longer verifies the report format.
        if not any(r.get("unit_sale_aud") for r in rows[:2]):
            data = error_envelope(6, "Cannot verify the house and unit summary format", meta)
        elif found:
            data = result_envelope(found, meta)
        else:
            data = error_envelope(6, "Cannot verify requested housing figures", meta)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Housing page unavailable: {exc}"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc)
        data = error_envelope(code, message, provenance(SOURCE, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
        if data["meta"].get("skipped"):
            print("Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ", file=sys.stderr)
    else:
        print(f"{OWNER} · {SOURCE} · updated {updated} · retrieved {meta['retrieved_at']}")
        print(f"Quarter ending {meta['latest_data']} · {len(found)} of {len(rows)} regions on one page · AUD")
        print(NOTE)
        if skipped:
            print("Skipped", len(skipped), *skipped, sep=" | ")
        for row in found:
            print(row["region"])
            for kind in ("house", "unit"):
                sale = row[kind + "_sale_aud"] or "unknown"
                rent = row[kind + "_rent_aud"] or "unknown"
                period = row[kind + "_rent_period"] or "unknown"
                count = row[kind + "_sales"]
                print(f"  {kind} · sales {count if count is not None else 'unknown'} · median sale {sale}"
                      f" · median rent {rent} · rent period {period}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
