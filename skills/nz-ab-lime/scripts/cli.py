#!/usr/bin/env python3
"""Read AB Lime's Winton price and blending charge tables."""
import html
import unicodedata
import argparse
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch  # noqa: E402

URL = "https://ablime.co.nz/lime-and-blends/price-list"
ZONE = "Pacific/Auckland"
PRODUCTS = {
    "Ag Lime": ["0-500 tonne", "> 500 tonne"],
    "Blended Lime": ["0-500 tonne", "> 500 tonne"],
    "Knaprock": ["1 tonne"],
    "Bagged AgLime": ["1000 kgs bulk bag", "500 kg bulk bag", "25 kg bags with pallet"],
}
CHARGES = {
    "Bagging Charge (for bulk bags)": " per tonne",
    "Bagging Charge (40kg)": " per tonne",
    "Pallets": "",
    "Bulk Bags": "",
    "Lime and Phosphate and/or Traces": " minimum charge plus $ per tonne over 10t",
    "Seed Mixes": " per blend up to 4 tonne $ per tonne blend over 4 tonne",
}
MONEY = r"\$[0-9]+\.[0-9]{2}"
NOTE = ("Published prices only, excluding GST. Dollars presumed NZD. The effective date "
        "is shown above products only (Pacific/Auckland). Separate blending charges have "
        "no explicit date. Pallet and bulk bag charge units unknown. Delivery costs unknown. No quotes.")


def age_warning(days):
    return " This price list is over 400 days old. Check for updates." if days > 400 else ""


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def lines(cell):
    values = re.split(r"<br\s*/?>", cell)
    if any("<" in v for v in values):
        raise ValueError("Unexpected markup in price list")
    return [" ".join(unescape(v).split()) for v in values]


def skip_item(name, skipped):
    bands = PRODUCTS.get(name, [])
    if len(bands) > 1:
        skipped.extend(f"{name} / {band}" for band in bands)
    else:
        skipped.append(name)


def rows(table, count, roster, skipped):
    if re.sub(r"<tr>.*?</tr>", "", table, flags=re.S).strip():
        raise ValueError("Unexpected table structure")
    seen, unknown = [], []
    for pos, row in enumerate(re.findall(r"<tr>(.*?)</tr>", table, re.S), 1):
        cells = re.findall(r"<td>(.*?)</td>", row, re.S)
        if not unescape(row.replace("<td>", "").replace("</td>", "")).strip():
            continue
        name = " ".join(unescape(cells[0]).split()) if cells else ""
        if name not in roster:
            unknown.append(re.sub(r"<[^>]*>", "", name)[:80] or f"row {pos}")
            continue
        seen.append(name)
        if (len(cells) != count or re.sub(r"<td>.*?</td>", "", row, flags=re.S).strip()
                or unescape(re.sub(r"<a [^>]+>Order online</a>", "", cells[-1])).strip()):
            skip_item(name, skipped)
            continue
        yield name, cells[1:-1]
    missing = [key for key in roster if key not in seen]
    if seen != [key for key in roster if key in seen] or (missing and not (len(missing) == len(unknown) == 1)):
        raise ValueError("Missing, duplicated or changed product or charge")
    if missing:
        unknown[0] += f" (missing {missing[0]})"
    skipped.extend(unknown)


def parse(page, today, skipped=None):
    if skipped is None:
        skipped = []
    if (not page.rstrip().endswith("</html>") or re.search(r"""\brel\s*=\s*['"]?next\b|[?&]page=|/page/\d+""", page, re.I)
            or len(re.findall(r"<table\b", page, re.I)) != 2):
        raise ValueError("Incomplete, changed or paged list")
    dates = re.findall(r"<h3>Effective from ([^<]+)</h3>", page)
    tables = re.findall(r"<table>(.*?)</table>", page, re.S)
    if (len(dates) != 1 or len(tables) != 2 or page.count("<h3>Blending Charges</h3>") != 1
            or not page.index("Effective from") < page.index("<table>") <
            page.index("<h3>Blending Charges") < page.rindex("<table>")):
        raise ValueError("Missing or misplaced product date or charge table")
    date = datetime.strptime(dates[0], "%d %B %Y").date()
    if date > today:
        raise ValueError("Product list future dated")
    notes = [lines(p)[0] for p in re.findall(r"<p>(\*[^<]+)</p>", page)]
    if ("*All prices are excluding GST" not in notes or len(notes) != 4
            or not any("rebate" in p and "over 500 tonne" in p for p in notes)):
        raise ValueError("Missing or changed GST or rebate terms")
    result = []
    for name, cells in rows(tables[0], 4, PRODUCTS, skipped):
        bands, prices = [re.split(r"<br\s*/?>", cell) for cell in cells]
        # A lost break could pair every following price with the wrong band.
        if len(bands) != len(prices) or len(bands) != len(PRODUCTS[name]):
            skip_item(name, skipped)
            continue
        for expected, label, amount in zip(PRODUCTS[name], bands, prices):
            band, price = (" ".join(unescape(v).split()) for v in (label, amount))
            if band != expected or not re.fullmatch(MONEY + r" per tonne\*?", price):
                skipped.append(f"{name} / {expected}")
                continue
            result.append(dict(kind="product", name=name, band=band, price=price,
                               effective_from=date.isoformat()))
    if not result:
        raise ValueError("No verifiable product prices")
    product_count = len(result)
    for name, (cell,) in rows(tables[1], 3, CHARGES, skipped):
        pattern = MONEY.join(re.escape(part) for part in ("$" + CHARGES[name]).split("$"))
        try:
            price = " ".join(lines(cell))
            if not re.fullmatch(pattern, price):
                raise ValueError("Changed charge or unit")
        except ValueError:
            skipped.append(name)
            continue
        result.append(dict(kind="charge", name=name, band=None, price=price, effective_from=None))
    if len(result) == product_count:
        raise ValueError("No verifiable charges")
    return date.isoformat(), notes, result


def holiday_hours(page, skipped):
    match = re.search(r"<h3><strong>(Christmas &amp; New Year Hours [^<]+)</strong></h3>(.*?)</div>", page, re.S)
    if match:
        heading = lines(match[1])[0]
        entries = re.findall(r"<p>([^<]*)</p>", match[2])
        if entries and not re.sub(r"<p>[^<]*</p>", "", match[2]).strip():
            hours = [value for entry in entries if (value := lines(entry)[0])]
            if hours:
                return dict(heading=heading, lines=hours)
        skipped.append(heading)
    return None


def search_text(value):
    term = re.sub(r"\bag\s*lime\b", "ag lime", plain(value))
    term = re.sub(r"(?<=\d),(?=\d{3}\b|\d{3}kg)", "", term)
    return re.sub(r"\bkgs\b", "kg", re.sub(r"(?<=\d)\s*kg", " kg", term))


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"ablime.co.nz"}, timeout=16, max_bytes=300_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8", "replace")


def read(argv):
    meta = provenance(URL, "AB Lime Limited")
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--query", help="substring of a product, band or charge name")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        if args.query is not None and not plain(args.query):
            raise InputError("Supply a nonblank search term")
        page = re.sub(r"<!--.*?-->", "", fetch_text(URL), flags=re.S)
        today = datetime.now(NZ).date()
        skipped = []
        date, notes, result = parse(page, today, skipped)
        hours = holiday_hours(page, skipped)
        meta.update(latest_data=date, notes=notes, scope=NOTE + age_warning((today - datetime.fromisoformat(date).date()).days),
                    total=len(result), paging_complete=True, holiday_hours=hours,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        if args.query:
            # Keep literal substrings such as "40k" alongside size and spelling aliases.
            boundary = r"(?<!\d)" if re.match(r"\d+ (?:kg|tonne)", search_text(args.query)) else ""
            patterns = [(normalise, re.compile(boundary + re.escape(normalise(args.query))))
                        for normalise in (plain, search_text)]
            result = [r for r in result if any(
                pattern.search(normalise(r["name"] + " " + (r["band"] or "")))
                for normalise, pattern in patterns)]
        if not result:
            if skipped:
                raise ValueError("Cannot verify selection with skipped entries: " + ", ".join(skipped))
            raise InputError("No matching AB Lime product, band or charge")
        meta["returned"] = len(result)
        return result_envelope(result, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Invalid AB Lime list: {exc}", meta)


def main(argv):
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"AB Lime | {URL} | retrieved {meta['retrieved_at']} | products from {meta['latest_data']}")
        print(f"{meta['returned']} of {meta['total']} entries on one page | {meta['scope']}")
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        for row in data["results"]:
            print(" | ".join(x for x in (row["kind"], row["name"], row["band"], row["price"]) if x))
        print(*meta["notes"], sep="\n")
        if meta["holiday_hours"]:
            print(meta["holiday_hours"]["heading"], *meta["holiday_hours"]["lines"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
