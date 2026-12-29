#!/usr/bin/env python3
"""Read Australian grill dimensions and prices."""
import argparse
from collections import Counter
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

ROOT = "https://www.barbequesgalore.com.au/products/"
NOTE = ("Default listing only. Undated AUD prices. Comparison amount is the store's compare-at price. "
        "Only key features, dimensions and selected specifications. Missing values are unknown. "
        "These measurements do not establish clearances, installation requirements or fit. Stock unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested resource")
    return body.decode("utf-8")


def require(value, message):
    if not value:
        raise ValueError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def display(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


EXTRA = {"Burners", "Number of main burners", "Fuel", "Main burner type", "Main burner megajoules (each)",
         "Cooking area", "Cooking grill", "Cooking grills", "Grill finish", "Cart", "Mobile cart",
         "Listing", "Colour", "Reversible hotplate", "Burner material", "Natural gas conversion",
         "Natural gas conversion available", "Main burner ignition", "Hood", "Hood temperature gauge",
         "Dishwasher-safe cooking grills", "Warming rack", "Warranty", "Grill system", "Burner system",
         "This listing", "Kit contents", "Barbecue", "Shipping", "Weight", "Package size class"}
EXTRA = {plain(label) for label in EXTRA}


def price(amount):
    require(re.fullmatch(r"\$(?:[1-9]\d{0,2})(?:,\d{3})*\.\d{2}", amount), "Unexpected AUD price")
    return amount[1:].replace(",", "")


def specs(group, table, skipped):
    pairs = re.findall(r"<dt>([^<]*)</dt>\s*<dd>(.*?)</dd>", table, re.S)
    require(pairs and len(pairs) == table.count("<dt") == table.count("<dd") ==
            table.count("</dd>"), "Incomplete specifications")
    labels = Counter(plain(key) for key, _ in pairs)
    result = []
    for pos, (key, raw) in enumerate(pairs, 1):
        label = display(key)
        value = display(raw).removesuffix(" See dimensions")
        if value == "See dimensions":
            value = ""
        if not plain(key) or not value or labels[plain(key)] > 1 or "\ufffd" in label + value:
            require(plain(key) != "sku", "Invalid model spec")
            skipped.append(dict(group=group, position=pos, name=label or f"Row {pos}",
                                reason="Blank, unreadable or duplicate specification"))
            continue
        result.append(dict(group=group, label=label, value=value))
    return result


def parse(page, url):
    page = visible_html(page, prices=True, retain_hidden=r'<s data-variant-compare(?:\s|>)')
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    require("</html>" in page and one(r'<link rel="canonical" href="([^"]+)"', page).removesuffix("/") == url,
            "Incomplete or redirected product")
    title = display(one(r"<h1>(.*?)</h1>", page))
    sku = one(r"<span data-pdp-sku-value>([^<]+)</span>", page)
    option = one(r"<option\b([^>]*\sselected(?=[\s=])[^>]*\sdata-sku=[^>]+)>", page)
    require(title and sku == one(r'data-sku="([^"]+)"', option) ==
            one(r"<h2>Specifications</h2>\s*<p>Product ID: ([^<]+)</p>", page),
            "Inconsistent product code")
    amount = one(r"<strong data-variant-price>([^<]+)</strong>", page)
    require(amount == one(r'data-price="([^"]+)"', option) ==
            one(r"data-sticky-price>([^<]+)</span>", page), "Price conflict")
    hidden, compare = one(r"<s data-variant-compare( hidden)?>([^<]*)</s>", page)
    require(bool(hidden) != bool(compare) and compare == one(r'data-compare="([^"]*)"', option),
            "Comparison price conflict")
    skipped = []
    rows = specs("Key features", one(r'<dl class="bbq-pdp-key-features">(.*?)</dl>', page), skipped)
    require(rows, "Missing key features")
    require(all(row["value"] == sku for row in rows if plain(row["label"]) == "sku"), "Conflicting model spec")
    dimensions = {"dimensions", "dimensions & cooking area"}
    groups = re.findall(r'<div class="bbq-pdp-spec-group">\s*<h3>([^<]+)</h3>\s*<dl>(.*?)</dl>', page, re.S)
    require(groups and len(groups) == page.count('class="bbq-pdp-spec-group"'), "Changed specification groups")
    dimension_count = sum(plain(g) in dimensions for g, _ in groups)
    for group, table in groups:
        for row in specs(display(group), table, skipped):
            label = plain(row["label"])
            if label == "sku":
                require(row["value"] == sku, "Conflicting model spec")
            if plain(group) in dimensions or label in EXTRA:
                rows.append(row)
    # Cart kits can have only carton measurements. Verify the separate kit layout.
    fields = Counter((plain(r["group"]), plain(r["label"])) for r in rows)
    required = {("key features", "kit"), ("model", "kit contents"), ("what is included", "cart"),
                ("what is included", "barbecue"), ("what is included", "shipping")}
    kit = all(fields[key] == 1 for key in required)
    require(dimension_count == 1 or (not dimension_count and kit), "Missing or changed specification groups")
    note = NOTE
    if not dimension_count:
        note += " Kit shipping measurements only. Assembled dimensions unknown."
    return rows, dict(name=title, sku=sku, price_aud=price(amount), compare_at_aud=price(compare) if compare else None,
                      latest_data=None, total_selected_specs=len(rows), paging_complete=True, note=note,
                      partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("grill", help="Barbeques Galore product slug or URL")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "Barbeques Galore", licence="No open data licence identified.")

    try:
        args = parser.parse_args(argv)
        slug = args.grill.strip().removeprefix(ROOT).removesuffix("/")
        if not re.fullmatch(r"[a-z0-9-]+", slug):
            slug = plain(slug).replace(" ", "-")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,148}", slug):
            raise InputError("Supply the clean product link or slug")
        url += slug
        page = fetch_text(url, allowed_hosts={"www.barbequesgalore.com.au"}, timeout=14, max_bytes=2_000_000)
        rows, info = parse(page, url)
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited:
            code, message = 2, "grill listing not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify grill listing: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {meta['note']}")
        print(meta["name"], meta["sku"], "AUD", meta["price_aud"], "compare-at",
              meta["compare_at_aud"] or "unlisted", "|", len(rows), "selected specs",
              "|", meta["skipped_count"], "skipped")
        for skip in meta["skipped"]:
            print("Skipped", skip["group"], skip["name"], skip["reason"])
        for row in rows:
            print(row["group"], "•", row["label"], row["value"])
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
