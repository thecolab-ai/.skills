#!/usr/bin/env python3
"""Read the City Firewood delivery price list for Christchurch and Canterbury."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.cityfirewood.co.nz"
URL = "https://www.cityfirewood.co.nz/pages/price-list"
INDEX = "https://www.cityfirewood.co.nz/sitemap.xml"
OWNER = "City Firewood"
LOCAL_AREA = "Most Christchurch suburbs, and Kaiapoi"
LOADS = ["1.5m³", "3m³", "4.5m³", "6m³", "7.5m³", "9m³"]
MONEY = r"\$(?:[1-9][0-9]{0,2}(?:,[0-9]{3})+|[1-9][0-9]*)(?:\.[0-9]{2})?"
HIDDEN = re.compile(r"<(?:template|script|s|strike|del|noscript)\b|\bhidden\b|display\s*:\s*none|"
                    r"line-through|\b(?:col|row)span\b|\ufffd", re.I)
NOTE = ("NZD. Delivery charged separately per load. Exact address charge at checkout. "
        "No availability or yard prices. Date is a page edit, no price validity period published.")


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)

    def resource(address):
        parts = urlsplit(address)
        params = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True, errors="strict")
        return parts.scheme, parts.netloc.lower(), parts.path.removesuffix("/"), sorted(params)

    if not final or resource(final) != resource(url):
        raise ValueError("Redirect changed the source path or query")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split()).replace(" ,", ",")


def fetch(url):
    return fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)


def modified(now):
    root = ET.fromstring(fetch(INDEX))
    links = [node.text for node in root.findall("{*}sitemap/{*}loc")
             if "/sitemap_pages_" in (node.text or "")]
    require(len(links) == 1 and re.fullmatch(
        r"https://www\.cityfirewood\.co\.nz/sitemap_pages_1\.xml\?from=[0-9]+&to=[0-9]+", links[0]),
        "unexpected pages sitemap")
    pages = ET.fromstring(fetch(links[0]))
    stamp, = [node.findtext("{*}lastmod") for node in pages.findall("{*}url")
              if node.findtext("{*}loc") == URL]
    dt = datetime.fromisoformat((stamp or "").replace("Z", "+00:00"))
    require(dt.tzinfo and dt <= now, "undated or future price list")
    return stamp, links[0], now - dt > timedelta(days=366)


def wood(cells, group, fee):
    name, = re.findall(r"<strong>([^<]+)</strong>", cells[0])
    description, = re.findall(r'<span class="d">([^<]+)</span>', cells[0])
    require(clean(name) and clean(description) and clean(cells[0]) == clean(name + " " + description),
            "changed name or description")
    prices = {}
    for label, cell in zip(["Per m³", *(size + " load" for size in LOADS)], cells[1:-2], strict=True):
        amount = clean(cell)
        require(f'data-l="{label}"' in cell and re.fullmatch(MONEY, amount), "bad price or size")
        prices[label] = amount
    require(clean(cells[-2]) == fee + " other areas" and 'data-l="Delivery"' in cells[-2]
            and clean(cells[-1]) == "Order", "changed delivery or order label")
    return dict(section="wood", name=clean(name), group=group, description=clean(description), prices=prices)


def delivery(cells, fee):
    area, price = map(clean, cells)
    require(area and "$" not in area, "bad delivery area")
    if area == "Further out":
        require(price == "By distance, shown at checkout", "changed distance rule")
    else:
        amounts = price.split(" to ")
        require(len(amounts) <= 2 and all(re.fullmatch(MONEY, v) for v in amounts), "bad delivery price")
        if len(amounts) == 2:
            require(float(amounts[0][1:].replace(",", "")) <= float(amounts[1][1:].replace(",", "")),
                    "reversed price range")
        if area == LOCAL_AREA:
            require(price == fee, "conflicting local fee")
    return dict(section="delivery", name=area, charge_per_load=price)


def table(block, group, fee):
    header = ["Area", "Delivery"] if group == "Delivery charges" else ["Wood", "Per m³", *LOADS, "Delivery", "Order"]
    pattern = r"<tr\b.*?</tr>"
    chunks = re.findall(pattern, block, re.S)
    outside = re.sub(pattern, "", block, flags=re.S)
    require(len(chunks) == block.count("<tr") and len(chunks) > 1 and not HIDDEN.search(outside + chunks[0])
            and [clean(s) for s in re.findall(r"<th\b[^>]*>(.*?)</th>", chunks[0], re.S)] == header,
            "changed columns or hidden table")
    rows, skipped = [], []
    # Count local rows before validation, even if a conflicting price is rejected.
    records = [(chunk, re.findall(r"<td\b.*?</td>", chunk, re.S)) for chunk in chunks[1:]]
    repeated_local = group == "Delivery charges" and sum(
        1 for _, cells in records if cells and plain(clean(cells[0])) == plain(LOCAL_AREA)
    ) > 1
    for pos, (chunk, cells) in enumerate(records, 1):
        try:
            require(len(cells) == len(header) == chunk.count("<td") and not HIDDEN.search(chunk)
                    and clean(chunk) == clean(" ".join(cells)), "hidden or changed row")
            if repeated_local and plain(clean(cells[0])) == plain(LOCAL_AREA):
                raise ValueError("duplicate local fee")
            rows.append(delivery(cells, fee) if group == "Delivery charges" else wood(cells, group, fee))
        except ValueError as exc:
            first = cells[0] if cells else ""
            name = clean(first.split("<br", 1)[0])
            skipped.append(f"{group} row {pos} {name or 'unknown'} ({exc})")
    return rows, skipped


def parse(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    canonical = re.findall(r'<link rel="canonical" href="([^"]*)"', page)
    require("</html>" in page and canonical in ([URL], [URL + "/"])
            and "<h1>Current Delivery Price List</h1>" in page
            and not re.search(r"""\brel\s*=\s*(?:['"][^'"<>]*\s|['"]?)next\b""", page, re.I), "wrong or incomplete price list")
    intro, = re.findall(r"<h2>Firewood prices</h2>\s*<p>(.*?)</p>", page, re.S)
    fee, = re.findall(rf"Delivery is ({MONEY}) per load to most Christchurch suburbs and Kaiapoi, any load size",
                      clean(intro))
    require(not HIDDEN.search(intro) and "per cubic metre (m³)" in clean(intro), "changed price basis")
    groups = re.findall(r'(<h[23]\b[^>]*>)([^<]+)</h[23]>\s*(<p>[^<]+</p>)\s*(<table class="cfw-t".*?</table>)',
                        page, re.S)
    require([g[1] for g in groups] == ["Ready to burn", "Burn later", "Delivery charges"]
            and page.count("<table") == len(groups), "changed table grouping")
    rows, skipped = [], []
    for tag, group, note, block in groups:
        try:
            require(not HIDDEN.search(tag + note) and clean(note), "hidden conditions")
            if group == "Delivery charges":
                require("any load size" in note and "exact charge for your address shows at checkout" in note,
                        "changed delivery terms")
            good, bad = table(block, group, fee)
            rows.extend(good)
            skipped.extend(bad)
        except ValueError as exc:
            skipped.append(f"{group} table ({exc})")
    counts = Counter((r["section"], r["name"].casefold()) for r in rows)
    unique = []
    for row in rows:
        if counts[row["section"], row["name"].casefold()] == 1:
            unique.append(row)
        else:
            skipped.append("duplicate " + row["name"])
    require(unique, f"no readable prices. {skipped}")
    return unique, skipped


def matches(row, term):
    name = plain(row["name"])
    if term in name:
        return True
    if row["section"] == "wood":
        # Also match whole words written together, e.g. offcuts / off cuts.
        compact = term.replace(" ", "")
        pattern = r"\b" + " ?".join(map(re.escape, compact)) + r"\b"
        return term == plain(row["group"]) or re.search(pattern, name) is not None
    return False


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", nargs="?", choices=("wood", "delivery"))
    parser.add_argument("--search", help="Wood name, drying group or delivery area")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise Invalid("Provide nonblank search text")
        stamp, sitemap, stale = modified(datetime.now(timezone.utc))
        rows, skipped = parse(fetch(URL))
        hits = [r for r in rows if (not args.section or args.section == r["section"])
                and matches(r, term)]
        meta = provenance(URL, OWNER, latest_data=stamp)
        meta.update(date_source=sitemap, note=NOTE + (" Stale page, over 366 days old." if stale else ""),
                    total=len(rows), returned=len(hits), skipped=skipped, partial=bool(skipped),
                    skipped_count=len(skipped), paging_complete=True, currency="NZD")
        if not hits:
            return error_envelope(6 if skipped else 2, "No verified match in partial price list" if skipped
                                  else "No matching wood, drying group or delivery area", meta)
        if any(row["section"] == "wood" for row in hits):
            meta["local_delivery"] = next((r for r in rows if r["section"] == "delivery"
                                           and r["name"] == LOCAL_AREA), None)
        return result_envelope(hits, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError, OverflowError) as exc:
        code, message = 6, f"Cannot verify price list. {exc}"
    return error_envelope(code, message, provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, m["retrieved_at"], file=sys.stderr)
        if m.get("partial"):
            print("Skipped", m["skipped_count"], *m["skipped"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"], "modified", m["latest_data"])
        print(m["returned"], "of", m["total"], "readable entries. Paging complete.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        if m.get("local_delivery") and m["local_delivery"] not in data["results"]:
            print(LOCAL_AREA, m["local_delivery"]["charge_per_load"], "delivery per load")
        for row in data["results"]:
            if row["section"] == "wood":
                print(row["group"], row["name"], row["description"], sep=" | ")
                print(*(k + " " + v for k, v in row["prices"].items()), sep=" | ")
            else:
                print(row["name"], row["charge_per_load"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
