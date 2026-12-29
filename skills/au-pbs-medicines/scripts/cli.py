#!/usr/bin/env python3
"""Read Australian PBS search and item pages."""
import argparse
import html
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import unstruck_prices, visible_html

HOST = "www.pbs.gov.au"
SITE = "https://" + HOST
OWNER = "Pharmaceutical Benefits Scheme"
LICENCE = "© Commonwealth of Australia. Personal reference use only except as permitted by law."
NOTE = ("No effective date shown. Amounts in AUD for the specified maximum quantity or amount. "
        "Check the PBS page for restrictions. Eligibility and personal charges unknown.")
CODE = r"[0-9]{1,6}[A-Z]"
LABELS = ["Max qty packs", "Max qty units", "# of repeats", "DPMQ", "Max safety net",
          "General Patient Charge"]
AMOUNT_LABELS = ["Max amount", "# of repeats", "DPMA", *LABELS[-2:]]


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


def same_request(url, final):
    expected, actual = urlsplit(url), urlsplit(final)
    return (actual.scheme == expected.scheme and actual.netloc == expected.netloc
            and actual.path.removesuffix("/") == expected.path.removesuffix("/")
            and sorted(parse_qsl(actual.query, keep_blank_values=True)) ==
            sorted(parse_qsl(expected.query, keep_blank_values=True)))


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def one(text, pattern):
    values = re.findall(pattern, text, re.S)
    if len(values) != 1 or not values[0].strip():
        raise ValueError("Missing or ambiguous PBS field")
    return values[0].strip()


def medicine_group(group, skipped):
    title = clean(one(group, r'class="search-results__title">(.*?)</h2>'))
    codes = one(group, r'href="/medicine/search\?term=([^"]+)" class="search-results__link"')
    forms = re.findall(r'href="/medicine/search\?term=([^"]+)" class="au-cta-link '
                       r'search-results-list__link">(.*?)</a>', group, re.S)
    seen = []
    presentations, missing = [], []
    for items, name in forms:
        ids = items.split("-")
        seen.extend(ids)
        if not clean(name) or not all(re.fullmatch(CODE, code) for code in ids):
            missing.append(f"{title} presentation ({items})")
            continue
        presentations.append(dict(presentation=clean(name), item_codes=ids))
    if (not title or not presentations or sorted(seen) != sorted(codes.split("-"))
            or len(set(seen)) != len(seen)):
        raise ValueError("Incomplete PBS search group")
    if skipped is not None:
        skipped.extend(missing)
    return dict(medicine=title, presentations=presentations)


def search(page, skipped=None):
    page = visible_html(page, prices=True)
    total = int(one(page, r'class="search-results__total"><b>([0-9]+)</b>'))
    groups = page.split('<div class="search-results__item">')[1:]
    if not groups or len(groups) != total:
        raise ValueError("Empty or incomplete PBS search. Try a more specific name.")
    rows = []
    for index, group in enumerate(groups, 1):
        try:
            rows.append(medicine_group(group, skipped))
        except ValueError:
            title = re.search(r'class="search-results__title">(.*?)</h2>', group, re.S)
            if skipped is not None:
                skipped.append(f"group {index} ({clean(title[1]) if title else 'unnamed'})")
    if not rows:
        raise ValueError("No verified medicine groups")
    return rows


def values(row, labels):
    fields = re.findall(r'<span class="cell-label">([^<]+): </span>(.*?)</td>', row, re.S)
    if [k for k, _ in fields] != labels:
        raise ValueError("Unexpected PBS quantity or price columns")
    return [clean(value) for _, value in fields]


def prices(amounts, base_key):
    result = {}
    for key, amount in zip((base_key, "max_safety_net_aud", "general_patient_charge_aud"),
                           amounts, strict=True):
        if amount == "Nil" and key != base_key:
            result[key] = amount
        elif re.fullmatch(r"\$[0-9]+(?:,[0-9]{3})*\.[0-9]{2}", amount):
            result[key] = amount[1:].replace(",", "")
        else:
            raise ValueError("Missing or unexpected PBS price")
    return result


def brand_details(row, labels, base_key, by_brand):
    name = clean(one(row, r'<a href="/browse/manufacturer/[^"]+"[^>]*>(.*?)</a>'))
    manufacturer = re.search(r'<a href="/browse/manufacturer/[^"]+" title="View ([^"]+)"', row)
    notes = re.findall(r'<div class="note">(.*?)</div>', row, re.S)
    brand = dict(name=name)
    if manufacturer:
        brand["manufacturer"] = html.unescape(manufacturer[1]).strip()
    if notes:
        brand["notes"] = [clean(note) for note in notes]
    cells = row.count("</td>")
    if not name or cells not in (1, 4) or len(re.findall(r"<td\b", row)) != cells:
        raise ValueError("Unexpected PBS brand layout")
    if cells == 4:
        brand.update(prices(values(row, labels[-3:]), base_key))
    else:
        # A summary applies only to a full-width brand cell. A narrower cell
        # could have lost the three columns containing its own charges.
        span = re.search(r'<td\b[^>]*\scolspan="([56])"', row)
        if (not span or int(span[1]) < len(labels) or by_brand or "cell-label" in row
                or "Brand premium applies" in row or "Additional charge" in row):
            raise ValueError("Missing brand prices")
    return brand


def item(page, code, skipped=None):
    page = visible_html(page, prices=True)
    unstruck_prices(page)
    if one(page, r'title="PBS Item code">([^<]+)</div>') != code:
        raise ValueError("PBS item code mismatch")
    form = clean(one(page, r'class="medicine-item__formandstrength">(.*?)</span>'))
    schedule = clean(one(page, r'class="medicine-item-info__schedule">(.*?)</medicine-info-row>'))
    authority = clean(one(page, r'class="medicine-item-info__authority">(.*?)</medicine-info-row>'))
    body = one(page, r'<tbody class="au-table__body [^"]+">(.*?)</tbody>')
    summary = one(body, r'<tr class="au-table__row">(.*?)</tr>')
    if 'class="cell-label">Max amount:' in summary:
        labels, base_key = AMOUNT_LABELS, "dpma_aud"
        maximum, repeats, *amounts = values(summary, labels)
        if not re.fullmatch(r"[0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)? [a-zA-Zµμ]+", maximum):
            raise ValueError("Invalid PBS maximum amount or unit")
        quantity = dict(max_amount=maximum, max_packs=None, max_units=None)
    else:
        labels, base_key = LABELS, "dpmq_aud"
        packs, units, repeats, *amounts = values(summary, labels)
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", packs) or not units.isdecimal():
            raise ValueError("Invalid PBS packs or units")
        quantity = dict(max_packs=packs if "." in packs else int(packs), max_units=int(units))
    if not all((form, schedule, authority)) or not repeats.isdecimal():
        raise ValueError("Invalid PBS details or repeats")
    by_brand = amounts == ["-"] * 3
    brand_rows = re.findall(r'<tr class="au-table__row row-brand">(.*?)</tr>', body, re.S)
    if len(re.findall(r"<tr\b", body)) != body.count("</tr>"):
        raise ValueError("Unclosed PBS price row")
    if not brand_rows or len(brand_rows) + 2 != body.count("</tr>") or body.count("cell-label") != (
            len(labels) + sum(row.count("cell-label") for row in brand_rows)):
        raise ValueError("Incomplete PBS price table")
    brands = []
    for index, row in enumerate(brand_rows, 1):
        try:
            brands.append(brand_details(row, labels, base_key, by_brand))
        except ValueError:
            link = re.search(r'<a [^>]+>(.*?)</a>', row, re.S)
            if skipped is not None:
                skipped.append(f"brand {index} ({clean(link[1]) if link else 'unnamed'})")
    if not brands:
        raise ValueError("No verified PBS brands")
    manner = re.search(r'class="medicine-item__manner-of-administration"><span>Manner of administration:</span>'
                       r'(.*?)</div>', page, re.S)
    return dict(item_code=code, presentation=form, schedule=schedule, authority=authority,
                manner_of_administration=clean(manner[1]) if manner else None,
                **quantity, max_repeats=int(repeats),
                item_prices=None if by_brand else prices(amounts, base_key), brands=brands)


def run(argv):
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    find = sub.add_parser("search", help="Find item codes for a medicine name")
    find.add_argument("name")
    detail = sub.add_parser("item", help="Look up one PBS item code")
    detail.add_argument("code", type=str.upper)
    for command in (find, detail):
        command.add_argument("--json", action="store_true")
    url = SITE + "/search"
    skipped = []
    try:
        args = parser.parse_args(argv)
        if args.action == "item":
            args.code = args.code.strip()
            if not re.fullmatch(CODE, args.code):
                raise Invalid("Enter a PBS item code from search")
            url = SITE + "/medicine/item/" + args.code
        else:
            args.name = plain(args.name)
            if not args.name or len(args.name) > 120:
                raise Invalid("Enter a medicine name up to 120 characters")
            url += "?" + urlencode({"term": args.name.strip()})
        data, _, final = nzfetch.fetch_bytes(url, timeout=10, allowed_hosts=[HOST], max_bytes=3_000_000)
        page = data.decode("utf-8")
        if not same_request(url, final) or "</html>" not in page:
            raise ValueError("Redirected or incomplete PBS result")
        page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
        if args.action == "search":
            term = one(page, r'class="search-subheading">You searched for <b>([^<]+)</b>')
            if html.unescape(term) != args.name.strip() or page.count('class="search-results__wrapper">') != 1:
                raise ValueError("Unconfirmed PBS search")
            # Search terms also appear in navigation and headings. Read the message in the results area.
            results = page.split('class="search-results__wrapper">', 1)[1]
            if "<b>No results!</b>" in results:
                if (results.count("<b>No results!</b>") != 1
                        or not re.match(r"\s*<p><b>No results!</b></p>\s*"
                                        r"<p>We're sorry, we can't seem to find what you were looking for\.</p>\s*"
                                        r'<h2 class="au-display-lg">We suggest you</h2>\s*<ul>.*?</ul>\s*</div>',
                                        results, re.S)
                        or "search-results__item" in page or "search-results__total" in page or "<pagination" in page
                        or re.search(r"""/medicine/(?:item|search)[/?]|rel\s*=\s*['"]?next\b|[?&]page=""", page, re.I)
                        or re.search(r"unavailable|unable to load|maintenance",
                                     clean(page.replace(f"<b>{term}</b>", "")), re.I)):
                    raise ValueError("Contradictory empty PBS result")
                meta = provenance(url, OWNER, licence=LICENCE)
                meta.update(total=0, returned=0, skipped=[], skipped_count=0, paging_complete=True, effective_date=None,
                            note="No PBS medicines listed. Coverage and prices unknown.")
                return result_envelope([], meta)
        if (page.count("<pagination") != 1 or '<pagination :total-pages="1" :page="1"' not in page
                or re.search(r"""\srel\s*=\s*['"]?next\b""", page, re.I)):
            raise ValueError("Missing pagination or multi-page PBS result. Narrow the search.")
        rows = search(page, skipped) if args.action == "search" else [item(page, args.code, skipped)]
        meta = provenance(url, OWNER, licence=LICENCE)
        note = NOTE
        if skipped:
            note += " Partial results. Skipped entries unknown."
        if args.action == "item" and rows[0]["item_prices"] and any(
                "general_patient_charge_aud" in b for b in rows[0]["brands"]):
            note += " Use separately listed brand prices where shown. Do not add a premium again."
        total = page.count('<div class="search-results__item">') if args.action == "search" else 1
        meta.update(total=total,
                    returned=len(rows), skipped=skipped, skipped_count=len(skipped),
                    paging_complete=not skipped, effective_date=None, note=note)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER, licence=LICENCE))
    except nzfetch.FetchError as exc:
        if args.action == "search" and exc.status == 400 and not exc.limited:
            return error_envelope(2, "PBS rejected the search (HTTP 400). Try a different medicine name.",
                                  provenance(url, OWNER, licence=LICENCE))
        if exc.status == 404 and not exc.limited:
            return error_envelope(2, "PBS page not found (HTTP 404)", provenance(url, OWNER))
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(skipped=skipped, skipped_count=len(skipped))
        return error_envelope(6, str(exc), meta)


def display_prices(row):
    label = "DPMA" if "dpma_aud" in row else "DPMQ"
    print(f"  AUD • {label} {row[label.lower() + '_aud']} • max safety net {row['max_safety_net_aud']} • "
          f"general patient charge {row['general_patient_charge_aud']}")


def main(argv):
    result = run(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], meta["source_url"], file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("Results", len(result["results"]), "of", meta["total"], "•", meta["note"])
        for row in result["results"]:
            if "medicine" in row:
                print(row["medicine"])
                for p in row["presentations"]:
                    print(" ", p["presentation"], "•", ", ".join(p["item_codes"]))
            else:
                print("{item_code} • {presentation} • {schedule} • {authority}".format(**row))
                if row["manner_of_administration"]:
                    print("Manner of administration", row["manner_of_administration"])
                quantity = "Max amount {max_amount}" if "max_amount" in row else "Max packs {max_packs} • Max units {max_units}"
                print((quantity + " • Max repeats {max_repeats}").format(**row))
                if row["item_prices"]:
                    display_prices(row["item_prices"])
                for brand in row["brands"]:
                    print(brand["name"], brand.get("manufacturer", ""), *brand.get("notes", []))
                    if "general_patient_charge_aud" in brand:
                        display_prices(brand)
    if "--json" not in argv and meta.get("skipped"):
        print("Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ", file=sys.stderr)
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
