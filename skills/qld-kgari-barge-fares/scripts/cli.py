#!/usr/bin/env python3
"""Read Mantaray Barges vehicle fares between Inskip Point and K’gari."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Mantaray Barges"
HOST = "mantarayfraserislandbarge.com.au"
URL = f"https://{HOST}/tickets/"
DIRECTIONS = {"return": "Return", "one-way": "One Way"}
WARNING = ("AUD assumed from the Queensland operator. Fare effective date and page update unknown. "
           "Prices may change. Official site at booking prevails. Ticket prices only. "
           "Permit costs, vehicle eligibility, availability and final charges unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def parse(page):
    if (page.count("</html>") != 1 or "\ufffd" in page or re.search(r"""rel=["']next""", page)
            or "woocommerce-pagination" in page):
        raise ValueError("Incomplete ticket page")
    empty_page.no_next_page(page)
    parts = re.split(r"(Return|One Way) Tickets\s*</button>", page)
    title_tag = '<h2 class="woocommerce-loop-product__title">'
    if (parts[1::2] != list(DIRECTIONS.values()) or page.count(title_tag) != 14
            or page.count('<ul class="products ') != 2 or page.count('class="price"') != 14):
        raise ValueError("Ticket sections or fare count changed")
    groups = {}
    for direction, section in zip(parts[1::2], parts[2::2], strict=True):
        grid, = re.findall(r'<ul class="products columns-1">(.*?)</ul>', section, re.S)
        items = re.findall(r'<li class="product type-product [^"]*">(.*?)</li>', grid, re.S)
        if len(items) != 7 or grid.count("<li") != 7 or grid.count("</li>") != 7:
            raise ValueError("Missing or additional vehicle fares")
        rows = {}
        for item in items:
            title, = re.findall(title_tag + r"([^<]+)</h2>", item)
            match = re.fullmatch(rf"(.+) \({direction}\)", clean(title))
            if not match:
                raise ValueError("Unexpected ticket title or fare restriction")
            vehicle = match[1]
            price, = re.findall(r'<span class="price">(.*?)</small>\s*</span>', item, re.S)
            amount, = re.findall(r"^\$ ([1-9]\d*\.\d{2}) inc\. GST$", clean(price))
            if vehicle in rows:
                raise ValueError("Duplicate vehicle")
            rows[vehicle] = dict(vehicle=vehicle, ticket=direction, price=amount, gst_included=True)
        groups[direction] = rows
    if groups["Return"].keys() != groups["One Way"].keys():
        raise ValueError("Different vehicle classes across fare lists")

    _, info = page.split("<h2>Important Information</h2>")
    text = clean(info)
    basis, = re.findall(r"All prices are based on the vehicle not the number of occupants\.", text)
    measurement, = re.findall(r"trailer measurements are taken from [^.]+\.", text)
    extra = re.findall(r"Incorrect (Trailer|Truck) will be \$([1-9]\d*(?:\.\d{2})?) payable to the deckhand", text)
    if [v for v, _ in extra] != ["Trailer", "Truck"] or text.count("payable to the deckhand") != 2:
        raise ValueError("Cannot verify incorrect ticket charges")
    return groups, dict(price_basis=basis, measurement=measurement, incorrect_ticket_charges=dict(extra))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("ticket", choices=DIRECTIONS)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, same_page=True)
        groups, rules = parse(page)
    except (ValueError, nzfetch.FetchError) as exc:
        code, message = 6, "Cannot verify the complete price lists and vehicle charges"
        if isinstance(exc, Invalid):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Network error: {exc}"
            if code == 4:
                message += " The site may require an Australian connection."
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    else:
        rows = list(groups[DIRECTIONS[args.ticket]].values())
        meta = provenance(URL, OWNER)
        meta.update(total=sum(map(len, groups.values())), returned=len(rows), paging_complete=True,
                    currency="AUD", currency_assumed=True, effective_date=None, warning=WARNING, **rules)
        data = result_envelope(rows, meta)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
        print(WARNING)
        print(meta["returned"], "of", meta["total"], "fares |", DIRECTIONS[args.ticket], "| GST included")
        for row in rows:
            print(row["vehicle"], "$" + row["price"])
        print(meta["price_basis"], meta["measurement"])
        for vehicle, charge in meta["incorrect_ticket_charges"].items():
            print("Incorrect", vehicle, "$" + charge, "payable to the deckhand")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
