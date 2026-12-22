#!/usr/bin/env python3
"""Look up names, ships and product codes on New Zealand's Russia Sanctions Register."""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
import unicodedata
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))

import nzfetch  # noqa: E402
import register  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

PAGE = ("https://www.mfat.govt.nz/en/countries-and-regions/europe/ukraine/russian-invasion-of-ukraine/"
        "sanctions/russia-sanctions-register")
HOSTS = {"www.mfat.govt.nz"}
PUBLISHER = "Ministry of Foreign Affairs and Trade"
LICENCE = "CC BY 4.0"
CACHE_SECONDS = 24 * 3600
CACHE_VERSION = 2
TYPES = {"organisation": "organisations", "person": "people", "ship": "ships"}
SCOPE = ("This covers New Zealand's Russia sanctions only. It does not cover United Nations, Iran or other countries' sanctions, "
         "terrorist designations, or who owns or controls a name.")
NOT_CLEARANCE = "No match on the register dated {date}. This is not clearance. {scope}"
PERSON_NOTE = ("A name match alone does not prove this is the same person. Compare the date of birth, citizenship and "
               "description with what is known.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def build_parser() -> argparse.ArgumentParser:
    root = Parser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True, parser_class=Parser)
    search = commands.add_parser("search", help="find an organisation, person or ship by name, or a ship by IMO number")
    search.add_argument("name")
    search.add_argument("--type", choices=sorted(TYPES), help="only this kind of record")
    search.add_argument("--limit", type=int, default=20, help="most results to show, 1 to 100 (default 20)")
    search.add_argument("--json", action="store_true")
    goods = commands.add_parser("goods", help="trade measures for an HS code or words in the goods description")
    goods.add_argument("code_or_words", help='4 to 10 digit HS code such as 8471.30, or words such as "wine"')
    goods.add_argument("--limit", type=int, default=50, help="most results to show, 1 to 100 (default 50)")
    goods.add_argument("--json", action="store_true")
    for name, text in (("exemptions", "exemptions MFAT has granted"), ("status", "register date and record counts")):
        commands.add_parser(name, help=text).add_argument("--json", action="store_true")
    return root


# ---- the register -------------------------------------------------------------------------


def find_register(page: str) -> tuple[str, str]:
    """(workbook address, date the page says it was updated)."""
    links = [(urljoin(PAGE, html.unescape(href)), re.sub(r"<[^>]+>|\s+", " ", label))
             for href, label in re.findall(r'<a\b[^>]*href="([^"]+\.xlsx)"[^>]*>(.*?)</a>', page, re.S | re.I)
             if "register" in href.casefold()]
    if len({url for url, _ in links}) != 1:
        raise ValueError(f"expected one register workbook on the page, found {len({url for url, _ in links})}")
    dated = re.search(r"Register:?\s+updated\s+(\d{1,2} \w+ \d{4})", " ".join(re.sub(r"<[^>]+>|&nbsp;", " ", page).split()))
    if not dated:
        raise ValueError("the page no longer says when the register was updated")
    return links[0][0], datetime.strptime(dated[1], "%d %B %Y").date().isoformat()


def cache_file() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nz-sanctions" / "register.json"


def load() -> tuple[dict, dict]:
    """The parsed register and its provenance. The page is read every time, so a new register is never missed."""
    url, updated = find_register(nzfetch.fetch_text(PAGE, timeout=20, allowed_hosts=HOSTS))
    path, key = cache_file(), [CACHE_VERSION, url, updated]
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved["key"] == key and 0 <= time.time() - saved["saved"] < CACHE_SECONDS:
            return saved["data"], saved["meta"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    body, _, _ = nzfetch.fetch_bytes(url, timeout=180, allowed_hosts=HOSTS)
    data = register.parse(body)
    meta = {**provenance(url, PUBLISHER, licence=LICENCE, latest_data=updated), "register_updated": updated, "register_page": PAGE}
    try:  # a failed cache write only costs a download next time
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(f".{os.getpid()}.tmp")
        temporary.write_text(json.dumps({"key": key, "saved": time.time(), "meta": meta, "data": data}), encoding="utf-8")
        temporary.replace(path)
    except OSError:
        pass
    return data, meta


# ---- commands -----------------------------------------------------------------------------


def bounded(rows: list[dict], limit: int) -> tuple[list[dict], dict]:
    if not 1 <= limit <= 100:
        raise InputError("--limit must be between 1 and 100")
    return rows[:limit], {"total": len(rows), "returned": min(limit, len(rows)), "complete": len(rows) <= limit}


def clean(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def search(args) -> tuple[list[dict], dict]:
    bounded([], args.limit)
    name = clean(args.name)
    imo = re.fullmatch(r"(?:IMO\b)?(?: ?(?:number|no)\b)?[ .:#-]*([0-9]{7})", re.sub(r"(?i)\bimo(?=[0-9])", "IMO ", name), re.I)
    if imo and not register.valid_imo(imo[1]):
        raise InputError(f"{imo[1]} is not a valid IMO ship number; check for a typing mistake")
    if not register.latin(name) or not re.search(r"[A-Za-z0-9]", name):
        raise InputError("the register is written in Latin letters; give the whole name in Latin letters")
    if not imo and (not re.search(r"[A-Za-z]", name) or re.search(r"(?i)\bimo(?:\b|[0-9])", name) and re.search(r"[0-9]", name)
                    or any(register.valid_imo(n) for n in re.findall(r"(?<![0-9])[0-9]{7}(?![0-9])", name))):
        raise InputError("this looks like a ship number that could not be read; give the 7 digits alone, and search the name separately")
    if imo and args.type not in (None, "ship"):
        raise InputError("an IMO number can only match a ship")
    data, meta = load()
    if imo:
        found = [{"match": "IMO number", **ship} for ship in data["ships"] if ship["imo"] == imo[1]]
    else:
        found = register.match_names([row for key in ([TYPES[args.type]] if args.type else TYPES.values()) for row in data[key]], name)
        # Some listed names are this short (RT, A7). Any other short text is too little to report "no match" on.
        if len("".join(register.tokens(name))) < 3 and not any(row["match"] == "exact name or alias" for row in found):
            raise InputError(f"no {args.type or 'entry'} is listed under exactly {name!r}, which is too short to search further; "
                             "give at least three letters of a name, or a 7-digit IMO number")
    for row in found:
        if row["kind"] == "person":
            row["note"] = PERSON_NOTE
    rows, counts = bounded(found, args.limit)
    meta = {**meta, **counts, "scope": SCOPE}
    if not found:
        meta["result"] = "no match"
        meta["note"] = NOT_CLEARANCE.format(date=meta["register_updated"], scope=SCOPE)
        if imo:
            meta["note"] += " It covers this IMO number only; search the ship's owner and operator too."
    else:
        close = [row for row in found if row["match"] != "similar spelling"]
        meta["result"] = "match" if close else "similar spellings only"
    if imo or args.type == "ship" or any(row["kind"] == "ship" for row in found):
        meta["bans_on_unnamed_ships"] = [row["name"] for row in data["general"] if row["measures"].get("ship_ban")]
    return rows, meta


def goods(args) -> tuple[list[dict], dict]:
    bounded([], args.limit)
    text = clean(args.code_or_words)
    words = register.tokens(text)
    # Anything holding a digit is a code: searching it as words would report "no match" for a code that is listed.
    is_code = any(c.isdigit() for c in text)
    if is_code and not text[0].isdigit():
        raise InputError("give the HS code alone, such as 8471.30; leave numbers out of a description search")
    if not is_code and (len("".join(words)) < 3 or not register.latin(text)):
        raise InputError("give an HS code or at least three Latin letters of a goods description")
    data, meta = load()
    span = register.read_code(text, data["trade"]) if is_code else None
    if is_code and not span:
        raise InputError(f"could not read {text!r} as one HS code; give 4, 6, 8 or 10 digits such as 8471.30, keep any leading zero, "
                         "and leave numbers out of a description search")
    found = register.goods_by_code(data["trade"], span) if span else register.goods_by_words(data["trade"], words)
    today = date.today().isoformat()
    for row in found:
        if row.get("expires", today) < today:
            row["past_published_expiry"] = True
    rows, counts = bounded(found, args.limit)
    meta = {**meta, **counts, "scope": SCOPE, "result": "match" if found else "no match"}
    if span:
        meta["code_read_as"] = "-".join(dict.fromkeys(span))
    else:
        meta["search_note"] = ("This finds the words MFAT used in its descriptions, not every measure on those goods. "
                               "Look up the HS code for that.")
    unreadable = [row["code_as_published"] for row in data["trade"] if row.get("unreadable_code")]
    if unreadable:
        meta.update(complete=False, unreadable_codes=unreadable)
    specific = [row for row in found if row["match"] != "applies to all goods"]
    if not specific:
        meta["result"] = "only measures on all goods" if found else "no match"
        meta["note"] = (f"No measure names this code or description on the register dated {meta['register_updated']}. This is not clearance. "
                        "Export controls and the Regulations can still apply. " + SCOPE)
        if unreadable:
            meta["note"] = "Some codes on the register could not be read and may cover this. " + meta["note"]
    return rows, meta


def run(args) -> tuple[list[dict], dict]:
    if args.command == "search":
        return search(args)
    if args.command == "goods":
        return goods(args)
    data, meta = load()
    if args.command == "exemptions":
        rows = sorted(data["exemptions"], key=lambda row: row["granted"], reverse=True)
        return rows, {**meta, "total": len(rows), "returned": len(rows), "complete": True}
    counts = {key: len(rows) for key, rows in data.items()}
    newest = max(row["sanctioned_from"] for key in ("organisations", "people", "ships") for row in data[key])
    return [{"register_updated": meta["register_updated"], "newest_sanction_date": newest, "records": counts,
             "general_measures": data["general"], "scope": SCOPE}], meta


def show(rows: list[dict], meta: dict) -> None:
    for row in rows:
        for key, value in row.items():
            if isinstance(value, dict):
                value = ", ".join(f"{k.replace('_', ' ')}: {'yes' if v is True else 'no' if v is False else v}" for k, v in value.items())
            elif isinstance(value, list):
                value = "; ".join(v["name"] if isinstance(v, dict) else str(v) for v in value)
            print(f"{key.replace('_', ' ')}: {'yes' if value is True else value}")
        print()
    if "result" in meta:
        print(f"Result: {meta['result']} ({meta['returned']} of {meta['total']} shown)")
    if meta.get("bans_on_unnamed_ships"):
        print("Ship bans that name no ship: " + "; ".join(meta["bans_on_unnamed_ships"]))
    if meta.get("unreadable_codes"):
        print("INCOMPLETE: codes on the register that could not be read: " + "; ".join(meta["unreadable_codes"]))
    if meta.get("search_note"):
        print(meta["search_note"])
    print(meta.get("note") or meta.get("scope") or SCOPE)
    print(f"Register updated {meta['register_updated']}; downloaded {meta['retrieved_at']}")
    print(f"Source: {PUBLISHER}, {meta['register_page']}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    retry_after = None
    try:
        args = build_parser().parse_args(argv)
        results, meta = run(args)
        if args.json:
            print(json.dumps(result_envelope(results, meta), indent=2, ensure_ascii=False))
        else:
            show(results, meta)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.RateLimited as exc:
        code, message, retry_after = 4, f"network error: rate limited: {exc}", exc.retry_after
    except nzfetch.Blocked as exc:
        code, message = 4, f"network error: blocked: {exc}"
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except ValueError as exc:
        code, message = 6, f"source schema changed: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(PAGE, PUBLISHER, licence=LICENCE), retry_after=retry_after), indent=2, ensure_ascii=False))
    else:
        print(f"nz-sanctions: {message}. This is not clearance.", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
