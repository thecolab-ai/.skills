#!/usr/bin/env python3
"""Read 99 Bikes NZ workshop service tables, including the package checkmarks."""
import unicodedata
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "99 Bikes New Zealand"
BASE = "https://www.99bikes.co.nz/pages/repairs"
URL = BASE + "?country=NZ"
PRICE = r"\$[0-9]+(?:\.[0-9]{2})?(?:/hr)?"
NOTE = ("NZD workshop listings, effective date unknown. All e-bikes require the add-on. "
        "Check the package banner, add-ons and Electronic table separately. If prices differ, "
        "the applicable rate is unknown. A dash means not included. Blank prices are unlisted.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(source):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", source)).split())


def label(value):
    if not value or "\ufffd" in value:
        raise ValueError("unreadable label")
    return value


def fold(value):
    return re.sub(r"\be bike\b", "electric bike", plain(value))


def price(value):
    if not re.fullmatch(PRICE, value):
        raise ValueError("unknown price format")
    return value


def cells(row, n, tag="td"):
    parts = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", row, re.S)
    if len(parts) != n or row.count("<" + tag) != n or row.count(f"</{tag}>") != n:
        raise ValueError("changed columns")
    if re.search(r"<(?:del|strike|s)\b|line-through|rowspan", row, re.I):
        raise ValueError("ambiguous rate")
    return parts


def symbol(cell):
    flags = re.findall(r'<span class="(check|minus)-icon" aria-label="([^"]+)"', cell)
    if text(cell) or flags not in ([("check", "Included")], [("minus", "Not Included")]):
        raise ValueError("unknown inclusion mark")
    return flags[0][1]


def table_rows(source):
    rows = re.findall(r"<tr\b.*?</tr>", source, re.S)
    if not rows or len(rows) != source.count("<tr") or len(rows) != source.count("</tr>"):
        raise ValueError("empty or incomplete table")
    return rows


def offer(section, name, full=None, club=None, with_service=None):
    return dict(section=section, name=label(name), full_price=full, club_price=club,
                with_service=with_service)


def row_classes(row):
    match = re.search(r"""\sclass\s*=\s*(['"])(.*?)\1""", row.partition(">")[0])
    return match[2].split() if match else []


def packages(rows, skipped):
    banner = label(text(rows[0]))
    if "E-bike" not in banner or not re.search(PRICE + " Club Price", banner):
        raise ValueError("missing e-bike price banner")
    columns = cells(rows[1], 5, "th")
    if not text(columns[0]).startswith("Service "):
        raise ValueError("missing service heading")
    plans = []
    for i, col in enumerate(columns[1:], 1):
        try:
            match = re.fullmatch(r"(.+?) Full Price (\S+) Club Price (\S+)", text(col))
            if not match:
                raise ValueError("missing package price")
            plans.append(offer("Packages", match[1], price(match[2]), price(match[3])))
        except ValueError as exc:
            skipped.append(f"Package {i} {text(col)[:80]}: {exc}")
            plans.append(None)
    split, = [i for i, row in enumerate(rows) if "addon-header-row" in row_classes(row)]
    if ("All E-bikes Require E-bike Add On" not in text(rows[split])
            or text(rows[split - 1]) != "Book A Service" or text(rows[-1]) != "Book A Service"
            or split < 4 or split >= len(rows) - 2):
        raise ValueError("changed package or add-on sections")
    features = []
    for i, row in enumerate(rows[2:split - 1], 1):
        try:
            name, *marks = cells(row, 5)
            features.append((label(text(name)), [symbol(mark) for mark in marks]))
        except ValueError as exc:
            skipped.append(f"Package feature {i} {text(row)[:90]}: {exc}")
    if not features:
        raise ValueError("missing inclusion matrix")
    counts = Counter(name.casefold() for name, _ in features)
    for name in counts:
        if counts[name] > 1:
            skipped.append(f"Repeated package feature: {name}")
    for i, plan in enumerate(plans):
        if plan:
            plan["features"] = {name: marks[i] for name, marks in features if counts[name.casefold()] == 1}
    return banner, [p for p in plans if p], rows[split + 1:-1]


def repairs(rows, kind, skipped):
    section = kind
    result = []
    for i, row in enumerate(rows, 1):
        classes = row_classes(row)
        if "service-addons-header" in classes and kind == "Repairs":
            if 'colspan="4"' not in row:
                raise ValueError("changed repair heading")
            section = label(text(cells(row, 1)[0]))
            continue
        if kind == "Repairs":
            if section == kind or re.search(r"colspan|rowspan|<th\b|<h2\b", row, re.I):
                raise ValueError("unclear repair category boundary")
            if "service-options" not in classes:
                if row.count("<td") != 4:
                    raise ValueError("unknown repair table structure")
                skipped.append(f"{section} row {i} {text(row)[:95]}: unrecognised service row")
                continue
        try:
            if kind == "Add-ons":
                name, club = map(text, cells(row, 2))
                if not club.startswith("Club Price "):
                    raise ValueError("changed add-on tier")
                item = offer(section, name, club=price(club.removeprefix("Club Price ")))
            elif kind == "Scooters":
                name, full, club = map(text, cells(row, 3))
                item = offer(section, name, price(full), price(club))
            else:
                name, full, club, extra = cells(row, 4)
                if text(extra):
                    service = price(text(extra))
                elif symbol(extra) == "Not Included":
                    service = "Not Included"
                else:
                    raise ValueError("unknown With Service rate")
                item = offer(section, text(name), price(text(full)), price(text(club)), service)
            result.append(item)
        except ValueError as exc:
            skipped.append(f"{section} row {i} {text(row)[:95]}: {exc}")
    return result


def parse(page):
    if (f"rel='canonical' href='{BASE}'" not in page or not page.rstrip().endswith("</html>")
            or re.findall(r'Shopify.currency = \{"active":"([^"]+)"', page) != ["NZD"]):
        raise ValueError("unexpected page or currency")
    empty_page.no_next_page(page)
    main, = re.findall(r"<main\b.*?</main>", page, re.S)
    tables = re.findall(r"<table\b.*?</table>", main, re.S)
    if len(tables) != 3 or main.count("<table") != 3 or main.count("</table>") != 3:
        raise ValueError("expected three workshop tables")
    package, scooter, options = map(table_rows, tables)
    if (list(map(text, cells(scooter[0], 3, "th"))) != ["Service", "Full Price", "Club Price"]
            or text(scooter[-1]) != "Book A Scooter Service" or len(scooter) < 3
            or list(map(text, cells(options[0], 4))) != ["", "Full Price", "Club Price", "With Service"]
            or len(options) < 3):
        raise ValueError("changed scooter or workshop columns")
    terms = [label(text(s)) for s in re.findall(r'<div class="table-disclaimer">(.*?)</div>', main, re.S)]
    scooter_heading, = re.findall(r'<h3 class="section-title">(Electric Scooter Servicing.*?)</h3>', main, re.S)
    install, = re.findall(r'<p class="small">(\^Standard part.*?)</p>', main, re.S)
    if (len(terms) != 2 or "Club Price" not in terms[0] or "Scooter" not in terms[1]
            or "Excl. all Parts" not in text(scooter_heading)):
        raise ValueError("missing service conditions")
    skipped = []
    banner, rows, addons = packages(package, skipped)
    rows += repairs(addons, "Add-ons", skipped)
    rows += repairs(scooter[1:-1], "Scooters", skipped)
    rows += repairs(options[1:], "Repairs", skipped)
    keys = [(r["section"], r["name"].casefold()) for r in rows]
    counts = Counter(keys)
    unique = []
    for key, row in zip(keys, rows):
        if counts[key] > 1:
            skipped.append(f"Repeated {key[0]} row: {row['name']}")
        else:
            unique.append(row)
    if not unique:
        raise ValueError("no verified prices")
    return unique, skipped, [banner, terms[0], label(text(install)), text(scooter_heading), terms[1]]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--query", help="words in the name and section, e.g. Packages or brake bleed")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.query is not None and not any(c.isalnum() for c in args.query):
            raise Invalid("Enter a workshop item or section")
        words = fold(args.query or "").split()
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.99bikes.co.nz"}, timeout=15, max_bytes=2_000_000, same_page=True)
        rows, skipped, conditions = parse(page)
        results = []
        for row in rows:
            name = fold(row["name"] + " " + row["section"])
            if all(word in name for word in words):
                results.append(row)
        if not results:
            if skipped:
                raise ValueError("No verified match in partial table. " + "; ".join(skipped[:3]))
            raise Invalid("No matching workshop row")
        ebike = {r["section"]: r["club_price"] for r in rows
                 if "electric bike" in fold(r["name"]) and "firmware" in fold(r["name"])}
        meta = provenance(URL, OWNER)
        meta.update(currency="NZD", effective_date=None, warning=NOTE, conditions=conditions,
                    ebike_club_prices=ebike, verified_prices=len(rows), returned=len(results),
                    paging_complete=True, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.UnexpectedReply:
        return error_envelope(6, "Invalid workshop response", provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, IndexError) as exc:
        return error_envelope(6, f"Cannot verify workshop rates: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(f"{m['returned']} of {m['verified_prices']} verified prices, one page")
        print(NOTE, *m["conditions"], sep="\n")
        for key, amount in m["ebike_club_prices"].items():
            print("E-bike Club", key, amount)
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], *m["skipped"], sep="\n")
        for r in data["results"]:
            print(r["section"], r["name"], "Full " + (r["full_price"] or "unlisted"),
                  "Club " + r["club_price"], "With Service " + (r["with_service"] or "unlisted"), sep=" | ")
            for name, flag in r.get("features", {}).items():
                print(" ", flag, name)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
