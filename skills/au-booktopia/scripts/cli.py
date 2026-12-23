#!/usr/bin/env python3
"""Read one Booktopia print edition by ISBN-13."""
import argparse
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.booktopia.com.au"
BASE = "https://" + HOST
TERMS = "Booktopia Terms of Business " + BASE + "/termsOfBusiness"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def isbn_from(value):
    value = value.strip()
    if value.startswith("https://"):
        url = urlsplit(value)
        if url.netloc != HOST or not re.fullmatch(r"/(?:[^/]+/)?book/[0-9]{13}\.html", url.path):
            raise InputError("Expected a www.booktopia.com.au print book URL")
        value = url.path.split("/")[-1][:-5]
    digits = value.replace("-", "").replace(" ", "")
    if not re.fullmatch("97[89][0-9]{10}", digits) or sum(
        int(digit) * (1 if i % 2 == 0 else 3) for i, digit in enumerate(digits)
    ) % 10:
        raise InputError("Use a valid book ISBN-13 or Booktopia print book URL")
    return digits


def field(record, key):
    value = record[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"missing {key}")
    return value.strip()


def parse_page(page, isbn, final):
    # The product component supplies format and publication date. Only the
    # matching structured Offer supplies an explicit currency and stock label.
    state, = re.findall(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page, re.S)
    props = json.loads(state, parse_float=Decimal)["props"]["pageProps"]
    product = props["product"]
    if (product["code"] != isbn or final != BASE + "/" + field(product, "productUrl")
            or not final.endswith(f"/book/{isbn}.html")):
        raise ValueError("redirect or product does not match the ISBN")
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    matches = []
    for block in blocks:
        objects = json.loads(block, parse_float=Decimal)
        for obj in objects if isinstance(objects, list) else [objects]:
            if isinstance(obj, dict) and obj.get("productID") == isbn:
                matches.append(obj)
    book, = matches
    if book["@type"] != ["Product", "Book"] or book["@id"] != final:
        raise ValueError("expected one matching print book")
    offer, = book["offers"]
    if (offer["@type"] != "Offer" or offer["url"] != final or offer["priceCurrency"] != "AUD"
            or offer["seller"]["name"] != "Booktopia"):
        raise ValueError("expected a single AUD offer from Booktopia")
    amount = offer["price"]
    if (type(amount) not in (int, Decimal) or not 0 < amount < 1_000_000
            or amount != product["salePrice"] or Decimal(amount).as_tuple().exponent < -2):
        raise ValueError("missing or inconsistent offer price")
    availability = None
    if "availability" in offer:
        label = field(offer, "availability")
        if not re.fullmatch(r"https://schema\.org/[A-Za-z]+", label):
            raise ValueError("invalid availability label")
        availability = label.rsplit("/", 1)[1]
    if product["isUnavailable"] is not False:
        raise ValueError("edition unavailable or availability unclear")
    published = field(product, "publicationDate")
    if date.fromisoformat(published).isoformat() != published:
        raise ValueError("unexpected publication date")
    return dict(isbn13=isbn, title=field(product, "displayName"), format=field(product, "bindingFormat"),
                publication_date=published, price_aud=f"{amount:.2f}", availability=availability,
                page_country=field(props, "countryCode"), url=final)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("edition", help="ISBN-13 or Booktopia print book URL")
    parser.add_argument("--json", action="store_true")
    url = BASE + "/"

    def meta():
        return provenance(url, "Booktopia Direct Pty Ltd", licence=TERMS)

    try:
        isbn = isbn_from(parser.parse_args(argv).edition)
        url = f"{BASE}/book/{isbn}.html"
        body, _, final = nzfetch.fetch_bytes(url, timeout=10, max_bytes=2_000_000,
                                             allowed_hosts=[HOST], expect_json=False)
        row = parse_page(body.decode("utf-8"), isbn, final)
        info = dict(meta(), total=1, paging_complete=True,
                    scope="Single edition. Offer update time and stock freshness unknown.")
        return result_envelope([row], info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
        return error_envelope(6, f"Cannot verify one Booktopia offer: {exc}", meta())


def main(argv):
    output = lookup(argv)
    if "--json" in argv:
        print(json.dumps(output, ensure_ascii=False))
    elif "error" in output:
        print(output["error"]["message"], file=sys.stderr)
    else:
        row, = output["results"]
        info = output["meta"]
        print(f"{row['title']} | {row['format']} | ISBN {row['isbn13']} | published {row['publication_date']}")
        print(f"AUD {row['price_aud']} | availability {row['availability'] or 'unknown'} | page country {row['page_country']}")
        print(f"{row['url']} retrieved {info['retrieved_at']} | {info['scope']}")
    return output.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
