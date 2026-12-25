#!/usr/bin/env python3
"""Read one Heathcotes NZ single-variant product page."""
import argparse
from datetime import date
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nztime
import empty_page  # noqa: E402
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.heathcotes.co.nz"
BASE = "https://" + HOST + "/"
RIGHTS = "Heathcote Appliances Limited. Website terms apply. No open licence identified."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def required(item, field):
    value = item.get(field) if isinstance(item, dict) else None
    if not isinstance(value, str) or not value.strip():
        raise ValueError("missing " + field)
    return value.strip()


def optional(item, field):
    value = item.get(field) if isinstance(item, dict) else None
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("invalid " + field)
    return value.strip() or None


def money(value):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", value) or Decimal(value) <= 0:
        raise ValueError("invalid price")
    return Decimal(value)


def parse(page, url, today):
    if "Client Challenge" in page:
        raise nzfetch.Blocked("Heathcotes challenge page. Try a home connection.")
    marker = "window.product = "
    if page.count(marker) != 1 or "</html>" not in page:
        raise ValueError("incomplete or missing product page")
    product, _ = json.JSONDecoder().raw_decode(page.split(marker)[1])
    empty_page.no_error(product)
    model = required(product, "style")
    name = required(product, "description")
    chosen = product.get("stylecolour")
    if BASE + required(chosen, "urlkey") != url:
        raise ValueError("product link mismatch")
    variants = chosen.get("variants")
    if not isinstance(variants, list) or len(variants) != 1:
        raise ValueError("expected a single variant for this colour")
    variant = variants[0]
    price = required(variant, "unitprice")
    displayed = required(variant, "displayunitprice").replace(",", "")
    schema = [empty_page.no_error(json.loads(v)) for v in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]
    products = [p for p in schema if isinstance(p, dict) and p.get("@type") == "Product"]
    if len(products) != 1 or products[0].get("sku") != model:
        raise ValueError("missing or conflicting model")
    offer = products[0].get("offers")
    if (required(offer, "@type") != "Offer" or offer.get("url") != url
            or offer.get("priceCurrency") != "NZD" or variant.get("currency") != "NZD"
            or not money(required(offer, "price")) == money(price) == money(displayed)):
        raise ValueError("conflicting offer, currency or price")
    expiry = offer.get("priceValidUntil")
    if expiry is not None and date.fromisoformat(required(offer, "priceValidUntil")) < today:
        raise ValueError("expired offer")
    notices = chosen.get("availability")
    if not isinstance(notices, list) or not notices:
        raise ValueError("missing availability labels")
    availability = [dict(label=required(n, "label"), text=optional(n, "text")) for n in notices]
    specs = product.get("specs")
    if not isinstance(specs, dict) or not specs or any(not k.strip() for k in specs):
        raise ValueError("missing specification table")
    values = {k: html.unescape(required(specs, k)) for k in specs}
    return dict(model=model, name=name, price=price, currency="NZD", price_valid_until=expiry,
                availability=availability, specifications=values, url=url)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("product", help="Heathcotes NZ product URL or slug")
    parser.add_argument("--json", action="store_true")
    url = BASE

    def meta():
        return provenance(url, "Heathcote Appliances Limited", licence=RIGHTS)

    try:
        args = parser.parse_args(argv)
        slug = args.product.removeprefix(BASE).removesuffix("/")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,219}-[a-z0-9]+", slug):
            raise InputError("Use the full Heathcotes product URL without query parameters, or its slug.")
        url += slug
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=12, max_bytes=3_000_000, same_page=True)
        row = parse(page, url, nztime.now().date())
        return result_envelope([row], dict(meta(), updated_at=None, total=1, returned=1, paging_complete=True,
                               note="Undated online listing only. No branch stock or delivery guarantee."))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify Heathcotes product ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        row = data["results"][0]
        print(row["name"], row["model"], "• NZD", row["price"])
        if row["price_valid_until"]:
            print("Price valid until", row["price_valid_until"])
        for notice in row["availability"]:
            print(f"{notice['label']} • {notice['text']}" if notice["text"] else notice["label"])
        for label, value in row["specifications"].items():
            print(f"{label}: {value}")
        print(info["note"])
        print(row["url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
