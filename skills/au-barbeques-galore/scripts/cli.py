#!/usr/bin/env python3
"""Read Australian grill dimensions and prices."""
import argparse
import html
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.barbequesgalore.com.au/products/"
NOTE = ("Default listing only. Undated AUD prices. Comparison amount is the store's compare-at price. "
        "Only key features, dimensions and selected specifications. Missing values are unknown. "
        "These measurements do not establish clearances, installation requirements or fit. Stock unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(value, message):
    if not value:
        raise ValueError(message)


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


EXTRA = {"Burners", "Number of main burners", "Fuel", "Main burner type", "Main burner megajoules (each)",
         "Cooking area", "Cooking grill", "Cooking grills", "Grill finish", "Cart", "Mobile cart",
         "Listing", "Colour", "Reversible hotplate", "Burner material"}


def price(amount):
    require(re.fullmatch(r"\$(?:[1-9]\d{0,2})(?:,\d{3})*\.\d{2}", amount), "Unexpected AUD price")
    return amount[1:].replace(",", "")


def specs(group, table):
    pairs = re.findall(r"<dt>([^<]+)</dt>\s*<dd>(.*?)</dd>", table, re.S)
    require(pairs and len(pairs) == table.count("<dt") == table.count("<dd") ==
            table.count("</dd>"), "Incomplete specifications")
    result = []
    for key, raw in pairs:
        value = plain(raw).removesuffix(" See dimensions")
        require(plain(key) and value, "Blank specification")
        result.append(dict(group=group, label=plain(key), value=value))
    require(len({r["label"] for r in result}) == len(result), "Duplicate specification")
    return result


def parse(page, url):
    require("</html>" in page and one(r'<link rel="canonical" href="([^"]+)"', page) == url,
            "Incomplete or redirected product")
    page = re.sub(r"<script\b.*?</script>|<!--.*?-->", "", page, flags=re.S)
    title = plain(one(r"<h1>(.*?)</h1>", page))
    sku = one(r"<span data-pdp-sku-value>([^<]+)</span>", page)
    option = one(r"<option\b([^>]*\bselected\b[^>]*data-sku=[^>]+)>", page)
    require(title and sku == one(r'data-sku="([^"]+)"', option) ==
            one(r"<h2>Specifications</h2>\s*<p>Product ID: ([^<]+)</p>", page),
            "Inconsistent product code")
    amount = one(r"<strong data-variant-price>([^<]+)</strong>", page)
    require(amount == one(r'data-price="([^"]+)"', option) ==
            one(r"data-sticky-price>([^<]+)</span>", page), "Price conflict")
    hidden, compare = one(r"<s data-variant-compare( hidden)?>([^<]*)</s>", page)
    require(bool(hidden) != bool(compare) and compare == one(r'data-compare="([^"]*)"', option),
            "Comparison price conflict")
    rows = specs("Key features", one(r'<dl class="bbq-pdp-key-features">(.*?)</dl>', page))
    dimensions = {"DIMENSIONS", "DIMENSIONS & COOKING AREA"}
    groups = re.findall(r'<div class="bbq-pdp-spec-group">\s*<h3>([^<]+)</h3>\s*<dl>(.*?)</dl>', page, re.S)
    require(len(groups) == page.count('class="bbq-pdp-spec-group"') and
            sum(plain(g).upper() in dimensions for g, _ in groups) == 1, "Missing or changed specification groups")
    for group, table in groups:
        for row in specs(plain(group), table):
            if row["label"] == "SKU":
                require(row["value"] == sku, "Conflicting model spec")
            if row["group"].upper() in dimensions or row["label"] in EXTRA:
                rows.append(row)
    return rows, dict(name=title, sku=sku, price_aud=price(amount), compare_at_aud=price(compare) if compare else None,
                      latest_data=None, total_selected_specs=len(rows), paging_complete=True, note=NOTE)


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
        slug = args.grill.removeprefix(ROOT)
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,148}", slug):
            raise InputError("Supply the clean product link or slug")
        url += slug
        page = nzfetch.fetch_text(url, allowed_hosts={"www.barbequesgalore.com.au"}, timeout=14, max_bytes=2_000_000)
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
        print(f"{url} • {meta['retrieved_at']} • {NOTE}")
        print(meta["name"], meta["sku"], "AUD", meta["price_aud"], "compare-at",
              meta["compare_at_aud"] or "unlisted", "|", len(rows), "selected specs")
        for row in rows:
            print(row["group"], "•", row["label"], row["value"])
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
