#!/usr/bin/env python3
"""Compare current pet and baby product prices across NZ online shops."""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import shops as shop_readers
from matching import drop_shared_barcodes, fill_brands, group_offers, is_size, parse_size, show_gtin, size_key, unit_price, valid_gtin, words
from provenance import error_envelope, provenance

SKILL = "nz-pet-baby-prices"
MAX_LIMIT = 8
PUBLISHER = "Several NZ shops; each offer names its own"


class InputError(ValueError):
    """Bad arguments, reported as a JSON envelope when --json is given."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def limit_arg(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a whole number") from exc
    if not 1 <= number <= MAX_LIMIT:
        raise argparse.ArgumentTypeError(f"must be between 1 and {MAX_LIMIT}")
    return number


def choose_shops(kind: str, names: str | None) -> list[shop_readers.Shop]:
    if names is None:
        return [s for s in shop_readers.SHOPS if kind == "all" or kind in s.kinds]
    known = {s.key: s for s in shop_readers.SHOPS}
    keys = [n.strip().lower() for n in names.split(",") if n.strip()]
    unknown = [k for k in keys if k not in known]
    if unknown or not keys:
        raise InputError(f"unknown shop {', '.join(unknown) or '(none given)'}; choose from: {', '.join(known)}")
    return [known[k] for k in dict.fromkeys(keys)]


def read_shop(shop: shop_readers.Shop, text: str, wanted: set[str], gtin: str | None, limit: int, get: Any) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Ask one shop: its status, its offers, and what it returned that is not an offer. A failure is never an empty success."""
    search = shop_readers.Search(shop, text, wanted, gtin, limit, get)
    record: dict[str, Any] = {"shop": shop.name, "id": shop.key, "status": "ok", "message": None}
    if gtin and not shop.barcodes:
        record.update(status="not_checked", message="this shop does not publish barcodes; search by name instead")
        return {**record, "offers": 0, "more_results": False, "source_url": shop.home, "retrieved_at": None}, [], []
    error: Exception | None = None
    try:
        shop.read(search)
    except (shop_readers.nzfetch.FetchError, shop_readers.PageChanged) as exc:
        error = exc
    except (KeyError, TypeError, ValueError, AttributeError, IndexError) as exc:
        error = shop_readers.PageChanged(f"unexpected data ({type(exc).__name__})")
    if error is None and search.failed_pages:
        error = search.failed_pages[0][1]
    if error is not None:
        status = "changed" if isinstance(error, shop_readers.PageChanged) else "blocked" if shop_readers.is_block(error) else "unavailable"
        reason = {"changed": f"the page format may have changed: {error}", "blocked": f"the shop refused this connection ({shop_readers.why(error)})", "unavailable": f"the shop could not be reached ({shop_readers.why(error)})"}[status]
        if search.offers or search.unpriced:  # a match without a price was still read
            record.update(status="partial", message=f"some products could not be read; {reason}")
        else:
            record.update(status=status, message=reason)
    elif search.offers and search.unpriced:
        record.update(message=f"{search.unpriced} more matching product(s) or size(s) without a price")
    elif search.unpriced:
        record.update(status="no_price", message=f"{search.unpriced} matching product(s) or size(s) found, but the shop shows no price for them")
    elif not search.offers:
        seen = f"; it returned for example: {'; '.join(search.other_titles[:3])}" if search.other_titles else ""
        record.update(status="no_match", message=f"no priced product in the results read {'had this barcode' if gtin else 'had every word searched for'}{seen}")
    return {**record, "offers": len(search.offers), "more_results": search.more, "other_results_ignored": search.unrelated, "other_titles_seen": search.other_titles,
            "results_without_price": search.unpriced, "search_note": search.note, "source_url": search.source_url, "retrieved_at": shop_readers.utc_now()}, search.offers, search.left_out


def size_status(record: dict[str, Any], offers: list[dict[str, Any]], unpriced: list[dict[str, Any]], wanted: dict[str, Any]) -> None:
    """Say what one shop has in the size asked for, not what it has in any size."""
    if record["status"] not in {"ok", "partial", "no_price"}:
        return
    priced = sum(is_size(o["pack_size"], wanted) for o in offers)
    without = sum(is_size(o["pack_size"], wanted) for o in unpriced)
    unclear = sum(size_key(o["pack_size"]) is None for o in [*offers, *unpriced])
    others = len(offers) + len(unpriced) - priced - without - unclear
    record.update(offers=priced, results_without_price=without)
    seen = f"{others} of another size and {unclear} with no clear size"
    if record["status"] == "partial":
        if not priced:
            record["message"] += f"; what was read has no priced {wanted['text']} pack ({without} without a price, {seen})"
    elif priced:
        record.update(status="ok", message=f"{without} more in this size without a price" if without else None)
    elif without:
        record.update(status="no_price", message=f"{without} matching product(s) in {wanted['text']} found, but the shop shows no price for them")
    else:
        record.update(status="no_match", message=f"nothing in {wanted['text']} in the results read; matching products: {seen}")


def public_offer(offer: dict[str, Any]) -> dict[str, Any]:
    size = offer["pack_size"]
    clear = bool(size and size["clear"])
    return {
        "shop": offer["shop"], "title": offer["title"], "variant": offer["variant"], "brand": offer["brand"],
        "pack_size": {k: size[k] for k in ("text", "count", "amount", "unit", "total")} if clear else None,
        "pack_size_note": None if clear else f"unclear: {size['note']}" if size else "not stated by the shop",
        "price_nzd": offer["price_nzd"], "price_type": offer["price_type"], "list_price_nzd": offer["list_price_nzd"],
        "unit_price": unit_price(offer["price_nzd"], size, offer["title"]), "stock": offer["stock"], "stock_text": offer["stock_text"], "seller": offer["seller"],
        "barcode": show_gtin(offer["gtin"]), "barcode_source": offer["barcode_source"] if offer["gtin"] else None,
        "price_time": offer["price_time"], "publisher": offer["shop"], "source_url": offer["source_url"], "retrieved_at": offer["price_time"],
    }


def compare(query: str, *, kind: str = "all", names: str | None = None, limit: int = 4, get: Any = shop_readers.fetch) -> dict[str, Any]:
    query = " ".join(query.split())
    gtin = valid_gtin(query)
    if query.isdigit() and len(query) >= 8 and not gtin:
        raise InputError(f"{query} is not a valid product barcode (wrong length or check digit)")
    wanted = set() if gtin else words(query)
    if not gtin and not wanted:
        raise InputError("name a product, for example: compare \"royal canin mini adult 8kg\"")
    wanted_size = None if gtin else parse_size(query)
    if wanted_size and not wanted_size["clear"]:
        raise InputError(f"the pack size in {query!r} is unclear ({wanted_size['note']}); give one size, such as 8kg or 12x85g")
    chosen = choose_shops(kind, names)
    # Shops match the product name; sizes are checked here against what each shop states.
    text = query if gtin or not wanted_size else shop_text(query)

    with ThreadPoolExecutor(max_workers=len(chosen)) as pool:  # one request at a time per shop
        answers = list(pool.map(lambda s: read_shop(s, text, wanted, gtin, limit, get), chosen))
    records = [record for record, _, _ in answers]
    offers = [offer for _, found, _ in answers for offer in found]
    left_out = [offer for _, _, others in answers for offer in others]
    for shop in shop_readers.SHOPS:
        if shop not in chosen:
            records.append({"shop": shop.name, "id": shop.key, "status": "not_checked", "message": "not selected for this search", "offers": 0,
                            "more_results": False, "source_url": shop.home, "retrieved_at": None})

    # Before the size filter, and with what was left out, which would hide that a shop uses one barcode twice.
    fill_brands(offers, left_out)
    warnings = drop_shared_barcodes(offers, left_out)
    size_filter = None
    if wanted_size:
        same = [o for o in offers if is_size(o["pack_size"], wanted_size)]
        unclear = sum(size_key(o["pack_size"]) is None for o in offers)
        size_filter = {"pack_size": wanted_size["text"], "other_sizes_left_out": len(offers) - len(same) - unclear, "unclear_sizes_left_out": unclear}
        for shop, (record, found, others) in zip(chosen, answers):
            size_status(record, found, [o for o in others if o.get("matches") and o["price_nzd"] is None], wanted_size)
        offers = same
    groups = group_offers(offers)
    skipped = [r["shop"] for r in records if r["status"] == "not_checked"]
    unread = [r["shop"] for r in records if r["status"] not in {"ok", "no_match", "no_price", "not_checked"}]
    if unread:
        warnings.append(f"Blocked or not fully read: {', '.join(unread)}. They may sell this product.")
    if skipped:
        warnings.append(f"Not checked: {', '.join(skipped)}.")
    more = [r["shop"] for r in records if r["more_results"]]
    if more:
        warnings.append(f"Some products or results were not read at: {', '.join(more)}. Use a fuller product name or a higher --limit.")
    warnings.extend(r["search_note"] for r in records if r.get("search_note"))
    if any(o["price_type"] == "member" for o in offers):
        warnings.append("Prices marked member need the shop's membership.")
    first = next((r for r in records if r["retrieved_at"]), None)
    meta = provenance(first["source_url"] if first else shop_readers.SHOPS[0].home, PUBLISHER, shop_readers.utc_now())
    results = [{"matched_by": g["matched_by"], "shop_count": g["shop_count"], "offers": [public_offer(o) for o in g["offers"]]} for g in groups]
    return {"meta": meta, "query": query, "barcode": show_gtin(gtin), "all_shops_checked": not unread and not skipped, "more_results_at": more, "size_filter": size_filter,
            "shops": records, "not_covered": shop_readers.NOT_COVERED, "warnings": warnings, "results": results}


def shop_text(query: str) -> str:
    """The query without its pack size, which shop searches handle badly."""
    kept = query.split()
    for span in (1, 2, 3, 4):  # "8kg", "90 pack", "12 x 85g", "3 x 30 pack"
        at = 0
        while at + span <= len(kept):
            rest = kept[:at] + kept[at + span:]
            if parse_size(" ".join(kept[at:at + span])) and words(" ".join(rest)) == words(query):
                kept = rest
            else:
                at += 1
    return " ".join(kept) or query


def failure(data: dict[str, Any]) -> tuple[int, str] | None:
    """An exit code when no shop answered, so a blocked run is never "no products found"."""
    statuses = {r["status"] for r in data["shops"] if r["retrieved_at"]}
    if not statuses:
        return 2, "none of the chosen shops can answer this search"
    if statuses & {"ok", "partial", "no_match", "no_price"}:
        return None
    detail = "; ".join(f"{r['shop']}: {r['message']}" for r in data["shops"] if r["retrieved_at"])
    code = 4 if "blocked" in statuses else 5 if "unavailable" in statuses else 6
    return code, f"no shop could be read. {detail}"


STOCK_WORDS = {"in_stock": "in stock", "out_of_stock": "out of stock", "in_store_only": "in store only", "unknown": "stock not stated"}


def print_offer(offer: dict[str, Any]) -> None:
    size = offer["pack_size"]["text"] if offer["pack_size"] else f"size {offer['pack_size_note']}"
    unit = f"${offer['unit_price']['nzd']:.2f}/{offer['unit_price']['per']}" if offer["unit_price"] else "no unit price"
    price = f"${offer['price_nzd']:.2f}" + (" member price" if offer["price_type"] == "member" else "")
    title = offer["title"] + (f" [{offer['variant']}]" if offer["variant"] else "")
    seller = f" | {offer['seller']}" if offer["seller"] else ""
    print(f"  {offer['shop']}: {price} | {size} | {unit} | {STOCK_WORDS[offer['stock']]}{seller}")
    print(f"    {title}")
    print(f"    {offer['source_url']}")


def print_comparison(data: dict[str, Any]) -> None:
    shared = [g for g in data["results"] if g["matched_by"]]
    single = [g for g in data["results"] if not g["matched_by"]]
    print(f"{data['query']}: {len(shared)} product(s) matched across shops, {len(single)} not matched. Prices read {data['meta']['retrieved_at']} (UTC).")
    if data["size_filter"]:
        f = data["size_filter"]
        print(f"Only {f['pack_size']}: left out {f['other_sizes_left_out']} offer(s) of another size and {f['unclear_sizes_left_out']} with no clear size.")
    for group in shared:
        print(f"\nSame product at {group['shop_count']} shops (matched by {'barcode' if group['matched_by'] == 'barcode' else 'brand, size and name'})")
        for offer in group["offers"]:
            print_offer(offer)
    if single:
        print("\nNot matched to another shop (do not compare these as one product)")
        for group in single:
            for offer in group["offers"]:
                print_offer(offer)
    print("\nShops")
    for r in data["shops"]:
        print(f"  {r['shop']}: {r['status'].replace('_', ' ')}" + (f", {r['offers']} offer(s)" if r["offers"] else "") + (f" - {r['message']}" if r["message"] else ""))
    print("  Never checked: " + "; ".join(f"{n['shop']} ({n['reason']})" for n in data["not_covered"]))
    for warning in data["warnings"]:
        print(f"Note: {warning}")


def list_shops() -> dict[str, Any]:
    now = shop_readers.utc_now()
    results = [{"id": s.key, "shop": s.name, "kinds": sorted(s.kinds), "publishes_barcodes": s.barcodes, "publisher": s.name, "source_url": s.home, "retrieved_at": now} for s in shop_readers.SHOPS]
    return {"meta": provenance(results[0]["source_url"], PUBLISHER, now), "not_covered": shop_readers.NOT_COVERED, "results": results}


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(prog=SKILL, description="Compare current pet and baby product prices across NZ online shops. Read-only.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("compare", help="search the shops and group offers for the same product")
    p.add_argument("query", help='product name, optionally with a pack size ("royal canin mini adult 8kg"), or a barcode')
    p.add_argument("--kind", choices=("pet", "baby", "all"), default="all", help="which shops to ask (default: all)")
    p.add_argument("--shops", help="comma-separated shop ids from the shops command; overrides --kind")
    p.add_argument("--limit", type=limit_arg, default=4, help=f"product pages to open at each shop that needs them, 1-{MAX_LIMIT} (default: 4)")
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    p = sub.add_parser("shops", help="list the shops covered and not covered (no network)")
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    as_json = "--json" in argv
    try:
        args = build_parser().parse_args(argv)
        data = list_shops() if args.command == "shops" else compare(args.query, kind=args.kind, names=args.shops, limit=args.limit)
    except InputError as exc:
        if as_json:
            meta = provenance(shop_readers.SHOPS[0].home, PUBLISHER, shop_readers.utc_now())
            print(json.dumps(error_envelope(2, str(exc), meta), indent=2, ensure_ascii=False))
        else:
            print(f"{SKILL}: {exc}", file=sys.stderr)
        return 2
    if args.command == "shops":
        if as_json:
            print(json.dumps(data, indent=2, ensure_ascii=False))
        else:
            for r in data["results"]:
                print(f"{r['id']}: {r['shop']} ({', '.join(r['kinds'])}) {r['source_url']}")
            for n in data["not_covered"]:
                print(f"Not covered: {n['shop']} - {n['reason']}")
        return 0
    failed = failure(data)
    if failed:
        code, message = failed
        if as_json:
            print(json.dumps(error_envelope(code, message, data["meta"], shops=data["shops"], not_covered=data["not_covered"]), indent=2, ensure_ascii=False))
        else:
            print(f"{SKILL}: {message}", file=sys.stderr)
        return code
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        print_comparison(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
