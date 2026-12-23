#!/usr/bin/env python3
"""Search DigitalNZ: historic newspapers, photos, museum, film and radio records."""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import unicodedata
import urllib.parse
from datetime import date
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "lib")]
import json_reply  # noqa: E402
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

API = "https://api.digitalnz.org"
HOSTS = ("api.digitalnz.org",)
PUBLISHER = "DigitalNZ (National Library of New Zealand) and its content partners"
LICENCE = (
    "DigitalNZ API terms: record descriptions are for NON-COMMERCIAL use; name the holder and link to source_link for each item. "
    "The items themselves have their own rights: see usage, rights and copyright on each record. "
    "https://digitalnz.org/about/terms-of-use/developer-api-terms-of-use"
)
PAPERS = "Papers Past"
FIELDS = (
    "id,title,description,creator,contributor,category,display_content_partner,content_partner,display_collection,"
    "primary_collection,publisher,display_date,date,rights,usage,copyright,license,rights_url,landing_url,source_url,updated_at"
)
USAGE = {"share": "Share", "modify": "Modify", "commercial": "Use commercially"}
FACETS = {
    "decade": "decade", "year": "year", "collection": "primary_collection", "partner": "content_partner",
    "category": "category", "usage": "usage", "paper": "collection",
}
MAX_PAGE = 100
FACET_PAGE = 350  # the most values DigitalNZ returns at once
# DigitalNZ also carries overseas catalogues. Left out unless asked for.
OVERSEAS = (
    "Trove", "Digital Public Library of America", "Europeana", "HathiTrust", "Deutsche Digitale Bibliothek",
    "The British Library", "Victoria and Albert Museum", "The National Archives UK", "National Library of Australia",
    "Picture Australia", "Museums Victoria", "State Library of Victoria", "State Library of New South Wales",
    "Australian National Maritime Museum", "Directory of Open Access Journals", "FigShare", "Freesound", "AgEcon Search", "Wikipedia",
)
CULTURAL_NOTE = (
    "Records may include taonga, tūpuna portraits or whakapapa. DigitalNZ does not mark these; check the holder's page for conditions before reusing"
)


class SkillError(Exception):
    def __init__(self, code: int, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise SkillError(2, message)


def fold(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).casefold()
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).replace("'", "").replace("’", "")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def fetch(path: str, query: list[tuple[str, Any]]) -> tuple[dict[str, Any], str]:
    url = f"{API}/{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
    try:
        data = json_reply.fetch_json(url, timeout=30, allowed_hosts=HOSTS)
    except nzfetch.RateLimited as exc:
        raise SkillError(4, "network error: DigitalNZ's daily limit (10,000 calls shared by everyone without a key) may be used up; try again tomorrow", exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise SkillError(4, f"network error: DigitalNZ blocked the request: {exc}") from exc
    except nzfetch.FetchError as exc:
        text = str(exc)
        if exc.limited:  # refused after being told to slow down, so not proof of anything
            raise SkillError(5, f"DigitalNZ unavailable: it asked for fewer requests, then answered {text}", exc.retry_after) from exc
        if "HTTP 404" in text and path.startswith("records/"):  # a missing search address is a fault, not "no record"
            raise SkillError(2, "DigitalNZ has no record with that id") from exc
        if "HTTP 400" in text:
            raise SkillError(6, f"DigitalNZ rejected the search, so its options may have changed: {text}") from exc
        raise SkillError(6 if "invalid json" in text.lower() else 5, f"DigitalNZ unavailable: {text}") from exc
    if not isinstance(data, dict):
        raise SkillError(6, "DigitalNZ returned an unexpected JSON shape")
    return data, url


def search(query: list[tuple[str, Any]]) -> tuple[dict[str, Any], str]:
    data, url = fetch("records.json", query)
    found = data.get("search")
    if not isinstance(found, dict) or not isinstance(found.get("result_count"), int) or not isinstance(found.get("results"), list):
        raise SkillError(6, "DigitalNZ search format changed")
    return found, url


def facet_values(field: str, query: list[tuple[str, Any]]) -> tuple[dict[str, int], int, str]:
    values: dict[str, int] = {}
    for page in range(1, 6):
        found, url = search([*query, ("per_page", 0), ("facets", field), ("facets_per_page", FACET_PAGE), ("facets_page", page)])
        facets = found.get("facets")
        batch = facets.get(field) if isinstance(facets, dict) else None
        if batch is None and found["result_count"]:
            raise SkillError(6, f"DigitalNZ no longer returns totals by {field}")
        values |= batch or {}
        if len(batch or {}) < FACET_PAGE:
            return values, found["result_count"], url
    raise SkillError(6, f"DigitalNZ has too many {field} values to read")


def exact_name(field: str, label: str, wanted: str) -> str:
    """DigitalNZ matches names exactly and answers a misspelt one with zero results. Find the real name first."""
    limit = [("and[primary_collection][]", PAPERS)] if label == "paper" else []
    names = [name for name in facet_values(field, limit)[0] if not (label == "paper" and name == PAPERS)]
    same = [name for name in names if fold(name) == fold(wanted)]
    part = [name for name in names if fold(wanted) and fold(wanted) in fold(name)]
    if same or len(part) == 1:
        return (same or part)[0]
    if part:
        raise SkillError(2, f"--{label} {wanted!r} matches several: {', '.join(sorted(part)[:12])}")
    raise SkillError(2, f"DigitalNZ has no {label} called {wanted!r}; list them with `facets --by {label}`")


def filters(args: argparse.Namespace) -> list[tuple[str, Any]]:
    query: list[tuple[str, Any]] = []
    text = getattr(args, "text", None)
    if text is not None:
        if not text.strip():
            raise SkillError(2, "the search text is empty")
        query.append(("text", text))
    for option, field in (("collection", "primary_collection"), ("partner", "content_partner"), ("category", "category"), ("paper", "collection")):
        value = getattr(args, option, None)
        if value:
            query.append((f"and[{field}][]", exact_name(field, option, value)))
    if getattr(args, "newspapers", False):
        query.append(("and[primary_collection][]", PAPERS))
    if getattr(args, "usage", None):
        query.append(("and[usage][]", USAGE[args.usage]))
    first, last = getattr(args, "from_year", None), getattr(args, "to_year", None)
    if getattr(args, "year", None) is not None:
        if first is not None or last is not None:
            raise SkillError(2, "use --year, or --from and --to, not both")
        first = last = args.year
    if first is not None or last is not None:
        first, last = 1000 if first is None else first, date.today().year if last is None else last
        if not 1000 <= first <= last <= date.today().year:
            raise SkillError(2, "years must run from earliest to latest and not be in the future")
        query.append(("and[year]", f"[{first} TO {last}]"))
    if not getattr(args, "include_overseas", False) and not getattr(args, "newspapers", False) and not getattr(args, "partner", None):
        query += [("without[content_partner][]", name) for name in OVERSEAS]
    return query


def https(url: Any) -> str | None:
    return re.sub(r"^http://(api\.digitalnz\.org)", r"https://\1", url) if isinstance(url, str) and url else None


def names(value: Any) -> list[str]:
    return [str(item) for item in value if item] if isinstance(value, list) else [str(value)] if value else []


def normalise(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict) or not raw.get("id") or "usage" not in raw or "landing_url" not in raw:
        raise SkillError(6, "DigitalNZ record format changed")
    description = " ".join(str(raw.get("description") or "").split())
    usage = names(raw["usage"])
    return {
        "id": raw["id"],
        "title": raw.get("title"),
        "description": description[:400] + ("..." if len(description) > 400 else ""),
        "creator": names(raw.get("creator")),
        "display_date": raw.get("display_date"),
        "date": str((names(raw.get("date")) or [""])[0])[:10] or None,
        "category": names(raw.get("category")),
        "holder": raw.get("display_content_partner") or ", ".join(names(raw.get("content_partner"))) or None,
        "collection": raw.get("display_collection"),
        "publication": names(raw.get("publisher")),
        "usage": usage or ["Unknown"],
        "rights": raw.get("rights") or "not stated",
        "copyright": names(raw.get("copyright")),
        "rights_url": raw.get("rights_url"),
        "link": raw["landing_url"],
        "source_link": https(raw.get("source_url")),
        "record_updated": raw.get("updated_at"),
    }


def cmd_search(args: argparse.Namespace) -> dict[str, Any]:
    if not 1 <= args.limit <= 100:
        raise SkillError(2, "--limit must be from 1 to 100")
    if not 1 <= args.page <= MAX_PAGE:
        raise SkillError(2, f"--page must be from 1 to {MAX_PAGE}, DigitalNZ's limit without a key; narrow the search by year, paper or collection instead")
    query = filters(args)
    page = [("per_page", args.limit), ("page", args.page), ("fields", FIELDS)]
    if args.sort == "oldest":
        page += [("sort", "date"), ("direction", "asc")]
    found, url = search([*query, *page])
    results = [normalise(raw) for raw in found["results"]]
    total = found["result_count"]
    seen = (args.page - 1) * args.limit + len(results)
    if not results and seen < total:
        raise SkillError(6, f"DigitalNZ counted {total} records but listed none on page {args.page}")
    warnings = [CULTURAL_NOTE]
    if any("Unknown" in r["usage"] or r["rights"] == "not stated" for r in results):
        warnings.append("Some items do not state their rights. Unknown is not permission: ask the holder")
    if args.newspapers:
        warnings.append("This index of Papers Past runs mostly from 1860 to 1920, with less to 1949 and nothing later. No result here does not mean Papers Past has none: also search https://paperspast.natlib.govt.nz/")
    elif not total:
        warnings.append("No match in DigitalNZ. The holder's own website may have more")
    if not args.newspapers and not args.include_overseas and not args.partner:
        warnings.append("Overseas catalogues such as Trove and Europeana are left out; add --include-overseas to search them")
    if not results and total:
        warnings.append(f"Page {args.page} is past the end: the {total} matches fill {-(-total // args.limit)} page(s) of {args.limit}")
    if seen < total:
        warnings.append(f"Showing {len(results)} of {total}; " + (f"use --page {args.page + 1} for more" if args.page < MAX_PAGE else "no more pages are available, so narrow the search"))
    meta = provenance(url, PUBLISHER, licence=LICENCE)
    meta |= {"total_matches": total, "returned": len(results), "page": args.page, "truncated": seen < total, "warnings": warnings}
    return result_envelope(results, meta)


def cmd_get(args: argparse.Namespace) -> dict[str, Any]:
    data, url = fetch(f"records/{args.id}.json", [("fields", FIELDS + (",fulltext" if args.fulltext else ""))])
    if not isinstance(data.get("record"), dict):
        raise SkillError(6, "DigitalNZ record format changed")
    record = normalise(data["record"])
    warnings = [CULTURAL_NOTE]
    if args.fulltext:
        text = data["record"].get("fulltext")
        if "Share" not in record["usage"]:
            record["fulltext"] = None
            warnings.append("Text left out: this item's rights do not allow sharing it. Read it at the link")
        elif not text:
            record["fulltext"] = None
            warnings.append("DigitalNZ holds no text for this item")
        else:
            record["fulltext"] = text
            warnings.append("The text was read by a machine from a scan, so expect wrong words and missing punctuation. Check the page image at the link before quoting")
    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=record["record_updated"])
    meta |= {"total_matches": 1, "returned": 1, "truncated": False, "warnings": warnings}
    return result_envelope([record], meta)


def cmd_facets(args: argparse.Namespace) -> dict[str, Any]:
    args.newspapers = args.newspapers or args.by == "paper"
    values, total, url = facet_values(FACETS[args.by], filters(args))
    if args.by == "paper":
        values.pop(PAPERS, None)
    rows = [{"value": name, "records": count} for name, count in values.items()]
    rows.sort(key=(lambda r: r["value"]) if args.by in ("decade", "year") else (lambda r: -r["records"]))
    shown = rows[: args.limit]
    warnings = ["One record can count under several values, so these need not add up to the total"]
    if len(shown) < len(rows):
        warnings.append(f"Showing {len(shown)} of {len(rows)} values; raise --limit")
    meta = provenance(url, PUBLISHER, licence=LICENCE)
    meta |= {"by": args.by, "records_total": total, "total_matches": len(rows), "returned": len(shown), "truncated": len(shown) < len(rows), "warnings": warnings}
    return result_envelope(shown, meta)


def show(command: str, data: dict[str, Any]) -> None:
    meta = data["meta"]
    print(f"{meta['returned']} of {meta['total_matches']} matches")
    for r in data["results"]:
        if command == "facets":
            print(f"{r['records']:>10}  {r['value']}")
            continue
        print(f"\n{r['title']} [{', '.join(r['category'])}] {r['display_date'] or 'undated'}")
        print(f"  {r['holder']} / {r['collection']} (id {r['id']})")
        print(f"  Reuse: {', '.join(r['usage'])} | Rights: {r['rights']}" + (f" | {'; '.join(r['copyright'])}" if r["copyright"] else ""))
        if r["description"]:
            print(f"  {r['description']}")
        print(f"  {r['link']}")
        if r.get("fulltext"):
            print(f"\n{r['fulltext']}")
    print()
    for warning in meta["warnings"]:
        print(f"! {warning}")
    print(f"{meta['licence']}\nSource: {API}/ | retrieved {meta['retrieved_at']}")


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="Search DigitalNZ")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_filters(p: argparse.ArgumentParser, *, papers_only: bool = False) -> None:
        if not papers_only:
            p.add_argument("--collection", help="for example 'Papers Past', 'NZ On Screen'")
            p.add_argument("--partner", help="holding organisation, for example 'NZ On Screen'")
            p.add_argument("--category", help="for example Images, Newspapers, Audio, Videos")
            p.add_argument("--include-overseas", action="store_true", help="also search Trove, Europeana and other overseas catalogues")
        p.add_argument("--year", type=int)
        p.add_argument("--from", dest="from_year", type=int, metavar="YEAR")
        p.add_argument("--to", dest="to_year", type=int, metavar="YEAR")
        p.add_argument("--usage", choices=sorted(USAGE), help="only items the holder marks as free to share, modify or use commercially")

    for name, text in (("search", "search every collection"), ("newspapers", "search Papers Past newspapers")):
        p = sub.add_parser(name, help=text)
        p.add_argument("text", help='words to find; use "double quotes" inside for an exact phrase')
        add_filters(p, papers_only=name == "newspapers")
        if name == "newspapers":
            p.add_argument("--paper", help="newspaper title, for example 'Evening Post'")
        p.add_argument("--sort", choices=("relevance", "oldest"), default="relevance")
        p.add_argument("--limit", type=int, default=20, help="1 to 100")
        p.add_argument("--page", type=int, default=1)
        p.set_defaults(func=cmd_search, newspapers=name == "newspapers")
        if name == "newspapers":
            p.set_defaults(include_overseas=False, partner=None)
    p = sub.add_parser("get", help="one record by id")
    p.add_argument("id", type=int)
    p.add_argument("--fulltext", action="store_true", help="include the scanned text when the item may be shared")
    p.set_defaults(func=cmd_get)
    p = sub.add_parser("facets", help="count matches by decade, collection, usage and so on")
    p.add_argument("text", nargs="?")
    p.add_argument("--by", choices=sorted(FACETS), required=True)
    p.add_argument("--newspapers", action="store_true", help="only Papers Past")
    add_filters(p)
    p.add_argument("--limit", type=int, default=50)
    p.set_defaults(func=cmd_facets)
    for command in sub.choices.values():
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = build_parser().parse_args(argv)
        if getattr(args, "limit", 1) < 1:
            raise SkillError(2, "--limit must be at least 1")
        data = args.func(args)
    except SkillError as exc:
        if "--json" in argv:
            print(json.dumps(error_envelope(exc.code, str(exc), provenance(f"{API}/records.json", PUBLISHER), retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"digitalnz-nz: {exc}", file=sys.stderr)
        return exc.code
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        show(args.command, data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
