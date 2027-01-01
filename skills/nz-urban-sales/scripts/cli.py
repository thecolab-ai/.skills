#!/usr/bin/env python3
"""Read Urban Sales NZ furniture and package sizes."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.urbansales.co.nz"
BASE = "https://" + HOST
LIMIT = 5
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,254}")
TERMS = "Urban Sales reserves rights. Written permission required for copying or distribution."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def read_source(url, *, as_json=False):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=[HOST], timeout=10, max_bytes=2_000_000 if as_json else 4_000_000,
        expect_json=as_json, accept="application/json,*/*" if as_json else "*/*")
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() not in (requested.netloc, requested.netloc + ":443")
            or landed.path not in (requested.path, requested.path + "/")
            or sorted(parse_qsl(landed.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(requested.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Unexpected destination or changed request parameters")
    return body.decode("utf-8", "replace")


def fetch(url):
    return json.loads(read_source(url, as_json=True))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def required(value, kind=str):
    if type(value) is not kind or (kind in (str, list) and not value) or (
        kind is str and (not value.strip() or "\ufffd" in value)
    ):
        raise ValueError(f"expected a non-empty {kind.__name__} field")
    return value


def money(value):
    if not re.fullmatch(r"[0-9]+\.[0-9]{2}", required(value)):
        raise ValueError("unexpected dollar amount")
    return value


def suggestions(data, skipped=None):
    if skipped is None:
        skipped = []
    items = data["resources"]["results"]["products"]
    if data != {"resources": {"results": {"products": items}}}:
        raise ValueError("unexpected suggestion response")
    if items == []:
        return []
    if len(required(items, list)) > LIMIT:
        raise ValueError("unexpected number of suggestions")
    counts = Counter(i["handle"] for i in items if isinstance(i, dict) and isinstance(i.get("handle"), str))
    rows = []
    for index, item in enumerate(items, 1):
        name = None
        try:
            if not isinstance(item, dict):
                raise ValueError
            name = item.get("title") or item.get("handle")
            handle = required(item["handle"])
            if not HANDLE.fullmatch(handle) or counts[handle] != 1:
                raise ValueError
            low, high = money(item["price_min"]), money(item["price_max"])
            if int(low.replace(".", "")) > int(high.replace(".", "")):
                raise ValueError
            rows.append(dict(title=required(item["title"]), handle=handle,
                             url=BASE + "/products/" + handle, min_nzd=low, max_nzd=high))
        except (KeyError, ValueError):
            skipped.append(f"Suggestion {index} ({name if isinstance(name, str) else 'unknown'})")
    if not rows:
        raise ValueError("No verifiable suggestions. Skipped " + ", ".join(skipped))
    return rows


def section(page, name, skipped=None):
    marker = f'id="collapsible-container-{name}"'
    if marker not in page:
        return None
    if page.count(marker) != 1:
        raise ValueError(f"duplicate {name} panel")
    block = page.split(marker)[1].split('id="collapsible-container-', 1)[0]
    fields = list(re.finditer(r'<h4 class="prd-specification__(category|title)">([^<]*)</h4>', block))
    count = block.count('class="prd-specification__title"')
    if (not count or count < block.count('class="prd-specification__value"')
            or len(fields) != count + block.count('class="prd-specification__category"')):
        raise ValueError(f"incomplete {name}")
    category = None
    rows = []
    for field in fields:
        label = html.unescape(field[2]).strip()
        if field[1] == "category":
            category = required(label)
            continue
        label = label.rstrip(":")
        try:
            match = re.match(r'\s*<(span|div) class="prd-specification__value">((?:[^<]|<br\s*/?>)*)</\1>',
                             block[field.end():])
            if not match:
                raise ValueError(f"incomplete {name}")
            lines = (html.unescape(line).strip() for line in re.split(r"<br\s*/?>", match[2]))
            value = required(", ".join(line for line in lines if line))
            rows.append(dict(label=required(label), value=value, category=category))
        except ValueError:
            if skipped is None:
                raise
            skipped.append(f"{name} ({label or 'unknown'})")
    if not rows and name == "product_dimensions":
        raise ValueError(f"incomplete {name}")
    return rows or None


def packages(rows):
    if rows is None:
        return None
    pairs = [(r["label"], r["value"]) for r in rows]
    total_key, total = pairs[0]
    if total_key != "Package Total Quantity" or not total.isdecimal():
        raise ValueError("unrecognised package total")
    boxes = []
    for key, value in pairs[1:]:
        if key == "Package Qty":
            key = "Package Quantity"
        if key == "Package Number":
            boxes.append({})
        if not boxes or key in boxes[-1]:
            raise ValueError("ambiguous package rows")
        boxes[-1][key] = value
    for box in boxes:
        if not {"Package Quantity", "Length", "Width", "Height"} <= box.keys():
            raise ValueError("incomplete box dimensions")
        qty = box["Package Quantity"]
        if not qty.isdecimal() or int(qty) < 1:
            raise ValueError("invalid box count")
    if (not boxes or sum(int(b["Package Quantity"]) for b in boxes) != int(total)
            or len({b["Package Number"] for b in boxes}) != len(boxes)):
        raise ValueError("inconsistent package count")
    return {"quantity": total, "boxes": boxes}


def message(page, label):
    # Preorder estimates have a tooltip after the visible label.
    values = re.findall(r'<span class="' + label + r'">([^<]+)(?:</span>|<div class="tooltip--wrapper">)', page)
    return html.unescape(values[0]).strip() or None if len(values) == 1 else None


def furniture(url, product, page, skipped=None):
    if (BASE + "/products/" + required(product["handle"]) != url or "</html>" not in page
            or f'<link rel="canonical" href="{url}"' not in page):
        raise ValueError("unexpected product or incomplete page")
    options = required(product["variants"], list)
    if len(options) != 1:
        raise InputError("multiple options, cannot attach dimensions to a single SKU")
    option = options[0]
    price = money(option["price"])
    sku = required(option["sku"])
    if option["price_currency"] != "NZD" or '"sku":' + json.dumps(sku) not in page:
        raise ValueError("expected NZD and matching SKU")
    if skipped is None:
        skipped = []
    dims = section(page, "product_dimensions", skipped)
    boxes = packages(section(page, "package_dimensions"))
    extras = {}
    for panel in ("key_details", "product_materials", "warranty"):
        try:
            extras[panel] = section(page, panel, skipped)
        except ValueError:
            skipped.append(panel)
            extras[panel] = None
    return dict(title=required(product["title"]), url=url, sku=sku, price_nzd=price,
                dimensions=dims, **extras,
                packages=boxes, dispatch=message(page, "highlight-text eta-messages"),
                stock_message=message(page, "product__inventory-text"))


def lookup(argv):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, argument, help_text in (
        ("search", "query", "up to five product suggestions"),
        ("product", "handle", "check a single-option item using a search handle"),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument(argument)
        if name == "search":
            command.add_argument("--literal", action="store_true", help="keep the original query spelling and punctuation")
        command.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Urban Sales", licence=TERMS)

    try:
        args = parser.parse_args(argv)
        skipped = []
        if args.command == "search":
            query = args.query.strip()
            # The storefront ranks ASCII model names such as 3-seater differently without the hyphen.
            if not args.literal and not query.isascii():
                query = plain(query)
            if not 1 <= len(query) <= 100 or not any(c.isalnum() for c in query):
                raise InputError("enter a keyword of 1–100 characters")
            url = BASE + "/search/suggest.json?" + urlencode({
                "q": query, "resources[type]": "product", "resources[limit]": LIMIT})
            rows = suggestions(fetch(url), skipped)
            info = dict(meta(), total=None, paging_complete=False,
                        scope="Suggestions only. No source date or catalogue total supplied.")
            if not rows:
                info["scope"] += " No suggestions listed. Stock unknown."
        else:
            if not HANDLE.fullmatch(args.handle):
                raise InputError("use a product handle from search")
            root = BASE + "/products/" + args.handle
            url = root + ".json"
            product = fetch(url)["product"]
            detail = meta()
            url = root
            page = read_source(url)
            rows = [furniture(root, product, page, skipped)]
            info = dict(meta(), latest_data=None, product_feed=detail,
                        total=1, paging_complete=True, scope="Single-option product. Feed timestamp reflects retrieval. Product update unknown.")
        info["returned"] = len(rows)
        info.update(partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        return result_envelope(rows, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        if isinstance(exc, nzfetch.UnexpectedReply) and "HTTP 404" in str(exc):
            return error_envelope(6, f"Source not found (HTTP 404). Check the handle. {exc}", meta())
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Unexpected storefront data ({exc})", meta())


def main(argv):
    result = lookup(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print(f"{info['returned']} returned. {info['scope']}")
        if info["partial"]:
            print("Skipped", info["skipped_count"], ", ".join(info["skipped"]))
        for row in result["results"]:
            if "sku" in row:
                print(f"{row['title']} • SKU {row['sku']} • NZD {row['price_nzd']}")
                print(f"Stock: {row['stock_message'] or 'unknown'} • Dispatch: {row['dispatch'] or 'unknown'}")
                for panel in ("dimensions", "key_details", "product_materials", "warranty"):
                    title = "Product dimensions" if panel == "dimensions" else panel.replace("_", " ").capitalize()
                    print(title, "" if row[panel] else "unknown")
                    for dim in row[panel] or []:
                        prefix = f"{dim['category']} • " if dim["category"] else ""
                        print(f"  {prefix}{dim['label']} {dim['value']}")
                if row["packages"]:
                    print("Package count:", row["packages"]["quantity"])
                    for box in row["packages"]["boxes"]:
                        print("  " + ", ".join(f"{k} {v}" for k, v in box.items()))
                else:
                    print("Packages unknown")
            else:
                print(f"{row['title']} • NZD {row['min_nzd']}–{row['max_nzd']} • {row['handle']}")
                print(row["url"])
        print(f"{info['source_url']} retrieved {info['retrieved_at']}")
        if "product_feed" in info:
            source = info["product_feed"]
            print(f"{source['source_url']} retrieved {source['retrieved_at']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
