#!/usr/bin/env python3
"""Find medicines in Medsafe's product database and link their official data sheets and consumer leaflets."""
from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
from medsafe_products import LEAFLET_TYPES, parse_leaflets, parse_product_detail, parse_products  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

SOURCE_URL = "https://www.medsafe.govt.nz/DbSearch/"
LEAFLET_URL = SOURCE_URL + "InfoSearch"
HOSTS = {"www.medsafe.govt.nz"}
PUBLISHER = "Medsafe (New Zealand Medicines and Medical Devices Safety Authority)"
LICENCE = (
    "Crown copyright. Personal, academic or clinical use with acknowledgement of the Medsafe website; commercial use "
    "needs Medsafe's written permission. Data sheets and consumer leaflets belong to the sponsor. "
    "https://www.medsafe.govt.nz/other/siteinfo.asp"
)
NOTICE = (
    "This is what Medsafe publishes, not medical advice. Do not start, stop or change a medicine because of it. "
    "Talk to your pharmacist, doctor or Healthline (0800 611 116)."
)
STATUSES = (
    "Consent given", "Provisional consent", "Not available", "Not available - Provisional consent", "Approval lapsed",
    "Consent refused", "Consent suspended", "Revoked", "Excluded product", "Pending", "Never approved",
    "Clinical trial", "Export only", "File closed", "NMA withdrawn",
)
CURRENT = ("Consent given", "Provisional consent")
LEAFLET_PAGE_SIZE = 20
MAX_SPONSOR_SEARCHES = 25


class InputError(ValueError):
    """Invalid input, reported with exit code 2."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def _fetch(url: str) -> str:
    return nzfetch.fetch_text(url, timeout=30, allowed_hosts=HOSTS)


def _url(base: str, **params: str) -> str:
    return base + "?" + urllib.parse.urlencode(params)


def _name(value: str) -> str:
    name = " ".join(value.split())
    if sum(char.isalnum() for char in name) < 3:
        raise InputError("give at least three letters of the medicine, ingredient or brand name")
    return name


def find_products(name: str) -> tuple[list[dict[str, object]], list[str]]:
    """Search ingredients, then brands. Medsafe lists every match on one page and states the count."""
    urls = [_url(SOURCE_URL, qry="Product", ingr=name), _url(SOURCE_URL, qry="Product", brand=name)]
    products: dict[str, dict[str, object]] = {}
    for url, reason in zip(urls, ("active ingredient", "trade name")):
        for product in parse_products(_fetch(url)):
            products.setdefault(str(product["product_id"]), {**product, "matched_on": []})["matched_on"].append(reason)
    return list(products.values()), urls


def search(args: argparse.Namespace) -> tuple[list[dict[str, object]], str, dict[str, object], list[str]]:
    name = _name(args.name)
    products, urls = find_products(name)
    counts = dict(Counter(str(item["status"]) for item in products))
    selected = [item for item in products if not args.status or str(item["status"]).casefold() == args.status.casefold()]
    # Current approvals first, so --limit never hides them behind lapsed products.
    selected.sort(key=lambda item: item["status"] not in CURRENT)
    results = selected[: args.limit]
    notes = []
    if not products:
        notes.append(
            "Medsafe's product database has no ingredient or trade name containing these words. That is not proof the medicine "
            "is unapproved or unsafe: check the spelling and the name used in New Zealand."
        )
    elif not selected:
        notes.append(f"Medsafe lists {len(products)} matching product(s), but none with the status {args.status!r}.")
    if len(results) < len(selected):
        notes.append(f"Showing {len(results)} of {len(selected)} products; raise --limit.")
    coverage = {
        "searched_urls": urls, "matching_products": len(products), "status_counts": counts,
        "selected": len(selected), "returned": len(results), "complete": bool(results) and len(results) == len(selected),
    }
    only_brand = products and not any("active ingredient" in item["matched_on"] for item in products)
    return results, urls[1 if only_brand else 0], coverage, notes


def leaflets(args: argparse.Namespace) -> tuple[list[dict[str, object]], str, dict[str, object], list[str]]:
    name = _name(args.name)
    params = {"med": name, **({"spon": _name(args.sponsor)} if args.sponsor else {})}
    url = _url(LEAFLET_URL, **params)
    total, rows = parse_leaflets(_fetch(url))
    searches, notes = 1, []
    found = {json.dumps(row, sort_keys=True): row for row in rows}
    if total > len(rows) and not args.sponsor:
        # Page 2 needs a live browser session, but the sponsor filter works by plain GET.
        sponsors = {str(row["sponsor"]): None for row in rows if row["sponsor"]}
        candidates = [item for item in find_products(name)[0] if item["sponsor"]]
        for statuses in (CURRENT, ("Not available",), ("Approval lapsed",)):
            sponsors.update({str(item["sponsor"]): None for item in candidates if item["status"] in statuses})
        for sponsor in list(sponsors)[:MAX_SPONSOR_SEARCHES]:
            if len(found) >= total:
                break
            _, rows = parse_leaflets(_fetch(_url(LEAFLET_URL, med=name, spon=sponsor)))
            found.update({json.dumps(row, sort_keys=True): row for row in rows})
            searches += 1
    documents = list(found.values())
    wanted = {"cmi": LEAFLET_TYPES["cmi"], "datasheet": LEAFLET_TYPES["data sheet"]}.get(args.type)
    selected = [row for row in documents if not wanted or row["type"] == wanted]
    results = selected[: args.limit]
    if not total:
        notes.append(
            "Medsafe lists no data sheet or consumer leaflet for these words. Many approved medicines have none, and spelling matters, "
            "so this says nothing about whether the medicine is approved. Use search to check."
        )
    elif not selected:
        notes.append(f"Medsafe lists documents for these words, but no {wanted} was among the {len(documents)} read.")
    if len(documents) < total:
        notes.append(
            f"PARTIAL: read {len(documents)} of the {total} documents Medsafe states. It shows {LEAFLET_PAGE_SIZE} at a time; "
            f"add --sponsor or use the brand name, or see {url}"
        )
    if len(results) < len(selected):
        notes.append(f"Showing {len(results)} of {len(selected)} documents; raise --limit.")
    if any(row["url"] is None for row in results):
        notes.append("Medsafe gave no usable PDF link for documents whose url is null.")
    coverage = {
        "source_total": total, "read": len(documents), "searches": searches, "selected": len(selected), "returned": len(results),
        "complete": bool(results) and len(documents) >= total and len(results) == len(selected),
    }
    return results, url, coverage, notes


def product(args: argparse.Namespace) -> tuple[list[dict[str, object]], str, dict[str, object], list[str]]:
    if not (args.product_id.isascii() and args.product_id.isdigit()):
        raise InputError("product ID must be a number from the search command")
    url = _url(SOURCE_URL + "ProductDetail", Product_id=args.product_id)
    record = parse_product_detail(_fetch(url), args.product_id)
    if record is None:
        raise InputError(f"Medsafe has no product with ID {args.product_id}")
    notes = [] if record["consumer_leaflet_url"] else ["Medsafe links no consumer leaflet from this product's page."]
    return [record], url, {"returned": 1, "complete": True}, notes


def _parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    child = commands.add_parser("search", help="products by active ingredient or trade name, with approval status")
    child.add_argument("name")
    child.add_argument("--status", type=lambda value: next((item for item in STATUSES if item.casefold() == value.casefold()), value), choices=STATUSES)
    child.set_defaults(run=search)
    child = commands.add_parser("leaflets", help="links to official data sheets and consumer leaflets")
    child.add_argument("name")
    child.add_argument("--type", choices=("cmi", "datasheet"), help="cmi is the consumer leaflet; datasheet is for health professionals")
    child.add_argument("--sponsor", metavar="NAME", help="company responsible for the medicine in New Zealand")
    child.set_defaults(run=leaflets)
    child = commands.add_parser("product", help="one product's status, classification and document links")
    child.add_argument("product_id")
    child.set_defaults(run=product)
    for name, child in commands.choices.items():
        if name != "product":
            child.add_argument("--limit", type=int, default=50, help="records to return, 1-1000 (default 50)")
        child.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def _format_human(payload: dict[str, object]) -> str:
    meta, lines = payload["meta"], []
    coverage = meta["coverage"]
    if "status_counts" in coverage:
        lines.append(f"{coverage['matching_products']} matching product(s): " + "; ".join(f"{key}: {value}" for key, value in coverage["status_counts"].items()))
    elif "source_total" in coverage:
        lines.append(f"Medsafe states {coverage['source_total']} document(s); read {coverage['read']}")
    for row in payload["results"]:
        if "type" in row:
            lines.append(f"- {row['type']}: {row['name']} ({row['active_ingredients']}) | {row['sponsor']} | {row['status']}\n  {row['url'] or 'no link'}")
            continue
        form = row.get("form_and_strength") or " ".join(filter(None, (row.get("dose_form"), row.get("strength"))))
        lines.append(f"- {row['trade_name']}, {form} | {row['status']} | {row['classification']} | {row['sponsor']}")
        lines.append(f"  Approved: {row['approval_date'] or 'not stated'} | ID {row['product_id']} | {row['source_url']}")
        for key, label in (("data_sheet_url", "Data sheet"), ("consumer_leaflet_url", "Consumer leaflet")):
            if row.get(key):
                lines.append(f"  {label}: {row[key]}")
    lines += [f"Note: {note}" for note in meta["notes"]]
    lines += [f"Source: {meta['publisher']}, {meta['source_url']} (retrieved {meta['retrieved_at']})", f"Terms: {meta['licence']}"]
    return "\n".join(lines)


def _fail(code: int, message: str, as_json: bool, retry_after: str | None = None) -> int:
    if as_json:
        payload = error_envelope(code, message, provenance(SOURCE_URL, PUBLISHER, licence=LICENCE), retry_after=retry_after)
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"medsafe-medicines-nz: {message}" + (f" (retry after: {retry_after})" if retry_after and "(retry after:" not in message else ""), file=sys.stderr)
    return code


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    as_json = "--json" in argv
    try:
        args = cli_args.parse(_parser(), argv)
        if not 1 <= getattr(args, "limit", 1) <= 1000:
            raise InputError("--limit must be between 1 and 1000")
        results, url, coverage, notes = args.run(args)
    except InputError as exc:
        return _fail(2, str(exc), as_json)
    except nzfetch.RateLimited as exc:
        return _fail(4, f"Medsafe rate-limited the request: {exc}", as_json, exc.retry_after)
    except nzfetch.Blocked as exc:
        return _fail(4, f"Medsafe blocked the request: {exc}", as_json, exc.retry_after)
    except nzfetch.FetchError as exc:
        return _fail(5, f"Medsafe is unavailable: {exc}", as_json, exc.retry_after)
    except ValueError as exc:
        return _fail(6, f"Medsafe's page format has changed: {exc}", as_json, nzfetch.earlier_wait())
    meta = provenance(url, PUBLISHER, licence=LICENCE)
    meta.update(coverage=coverage, notes=[NOTICE, *notes])
    payload = result_envelope(results, meta)
    print(json.dumps(payload, indent=2, ensure_ascii=False) if as_json else _format_human(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
