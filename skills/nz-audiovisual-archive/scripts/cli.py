#!/usr/bin/env python3
"""Find public Ngā Taonga catalogue references. Fetch one page of metadata only."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

BASE = "https://www.ngataonga.org.nz"
URL = BASE + "/api/v2/collection/search/"
OWNER = "Ngā Taonga Sound & Vision"


def keywords(text):
    """Keep punctuation that changes catalogue searches, including phrase quotes."""
    text = html.unescape(text)
    text = re.sub(r"(?<=\w)[‘’ʼ](?=\w)", "'", text)
    text = re.sub("[‘’“”„‟]", "", text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    code = re.sub("[‐‑‒–—―−]", "-", text)
    if re.fullmatch(r"[A-Za-z0-9_-]*[0-9][A-Za-z0-9_-]*", code):
        return code
    term = " ".join(re.sub("[‐‑‒–—―−]", " ", text).split())
    return term if term.strip(" \"'-") else ""


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def check_url(requested, final):
    # Compare decoded parameters, including blank filters and repeated values.
    def identity(url):
        parts = urlsplit(url)
        path = unquote(parts.path, errors="strict").removesuffix("/")
        return (parts.scheme, parts.netloc.lower(), path,
                parse_qs(parts.query, keep_blank_values=True, errors="strict"))

    if identity(requested) != identity(final):
        raise ValueError("Source changed the requested page or search")


def parse(payload, page, online):
    total, size, pages = (payload[k] for k in ("count", "page_size", "num_pages"))
    items, closest = payload["results"], payload["closest_matches"]
    if (any(type(payload[k]) is not int for k in ("count", "page_size", "num_pages",
                                                   "current_page", "paging_start", "paging_end"))
            or size < 1 or total < 0 or pages != (total + size - 1) // size
            or not isinstance(items, list) or type(closest) is not bool):
        raise ValueError("Unexpected search response")
    if payload.get("error") or payload.get("errors"):
        raise ValueError("Archive search error")
    if page > max(1, pages):
        raise Invalid("Page past the end of the search")
    # Facets include both the online subset and the overall matches.
    availability = {}
    if not total or "filters_facets" in payload:
        facets = payload["filters_facets"]
        choices = facets["available_online"]
        if not isinstance(choices, list) or len(choices) != 2:
            raise ValueError("Missing archive availability filters")
        counts = {entry["name"]: entry["count"] for entry in choices}
        if (set(counts) != {"online", "all"} or any(type(n) is not int or n < 0 for n in counts.values())
                or counts["online"] > counts["all"] or counts["online" if online else "all"] != total):
            raise ValueError("Inconsistent archive availability counts")
        availability = dict(online_total=counts["online"], all_total=counts["all"])
    if not total:
        fields = {"count", "page_size", "paging_start", "paging_end", "current_page", "num_pages",
                  "filters_facets", "search_engine", "closest_matches", "results"}
        if (set(payload) != fields or items or closest or payload["current_page"] != 1
                or payload["paging_start"] or payload["paging_end"] or payload["search_engine"] != "elasticsearch"):
            raise ValueError("Inconsistent empty archive search")
        if any(not isinstance(facets[key], list) or (not counts["all"] and facets[key])
               for key in ("media_type", "category", "place_of_production")):
            raise ValueError("Inconsistent empty archive filters")
        return [], dict(closest_matches=closest, total=0, page=1, pages=0,
                        next_page=None, paging_complete=True, skipped=[], **availability)
    start, end = (page - 1) * size + 1, min(total, page * size)
    if (page > pages or payload["current_page"] != page or payload["paging_start"] != start
            or payload["paging_end"] != end or len(items) != end - start + 1):
        raise ValueError("Out of range, changed or incomplete page")
    first, omitted = {}, {}
    for position, item in enumerate(items, start):
        try:
            row = record(item, online)
        except (KeyError, TypeError, ValueError):
            ref = item.get("reference_number") if isinstance(item, dict) else None
            name = ref if isinstance(ref, str) and re.fullmatch(r"[a-zA-Z0-9_-]+", ref) else "unknown"
            omitted[position] = name
            continue
        ref = row["reference_number"]
        if ref not in first:
            first[ref] = (position, row)
            continue
        omitted[position] = ref
        original, previous = first[ref]
        if any(previous[k] != row[k] for k in ("title", "media_type", "year", "available_online")):
            omitted[original] = ref
    records = [row for position, row in first.values() if position not in omitted]
    skipped = [f"{name} (result {pos})" for pos, name in sorted(omitted.items())]
    if not records:
        raise ValueError("No verifiable records on non-empty page")
    if availability:
        flagged = sum(r["available_online"] for r in records)
        if (flagged > availability["online_total"]
                or len(records) - flagged > availability["all_total"] - availability["online_total"]):
            raise ValueError("Record flags disagree with archive availability counts")
    return records, dict(closest_matches=closest, total=total, page=page, pages=pages,
                         next_page=page + 1 if page < pages else None, paging_complete=pages == 1 and not skipped,
                         skipped=skipped, **availability)


def record(item, online):
    ref, path = item["reference_number"], item["url"]
    if (item["type"] != "CollectionItem" or not re.fullmatch(r"[a-zA-Z0-9_-]+", ref)
            or path != f"/search-use-collection/search/{ref}/"):
        raise ValueError("Unexpected record reference or link")
    flag, year = item["available_online"], item["year"]
    if type(flag) is not bool or (online and not flag):
        raise ValueError("Cannot verify online flag")
    if year is not None and (type(year) is not int or not 1000 <= year <= 9999):
        raise ValueError("Unexpected item year")
    for key in ("title", "media_type"):
        if not isinstance(item[key], str) or not item[key].strip() or "\ufffd" in item[key]:
            raise ValueError(f"Missing {key}")
    other = item.get("other_title")
    return dict(reference_number=ref, url=BASE + path, available_online=flag, year=year,
                title=item["title"].strip(), media_type=item["media_type"],
                other_title=other.strip() if isinstance(other, str) and "\ufffd" not in other and other.strip() else None)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="Archive keywords or reference number")
    parser.add_argument("--verbatim", action="store_true", help="Send the trimmed query without normalisation")
    parser.add_argument("--online", action="store_true", help="Only records flagged available online")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url, retry = URL, None
    try:
        args = parser.parse_args(argv)
        term = args.query.strip() if args.verbatim else keywords(args.query.strip())
        if len(args.query.strip()) > 120 or not 1 <= len(term) <= 120 or args.page < 1:
            raise Invalid("Use 1–120 characters and a positive page number")
        params = dict(search=term, page=args.page)
        if args.online:
            params["available_online"] = "true"
        url += "?" + urlencode(params)
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.ngataonga.org.nz"}, timeout=15,
                                            max_bytes=2000000, accept="application/json,*/*", expect_json=True)
        check_url(url, final)
        payload = json.loads(raw.decode("utf-8"))
        rows, info = parse(payload, args.page, args.online)
        note = "Closest matches only. " if info["closest_matches"] else ""
        note += ("Catalogue search may include related records. Update date unknown. "
                 "Online flags cannot confirm full playback, supply or reuse rights.")
        skipped = info["skipped"]
        info.update(partial=bool(skipped), skipped_count=len(skipped))
        if skipped:
            note += f" Skipped {len(skipped)}: " + ", ".join(skipped)
        if not rows:
            note += " No records listed for this search. Other holdings are unknown."
        meta = provenance(url, OWNER, licence="All rights reserved")
        meta.update(info, returned=len(rows), online_only=args.online, warning=note)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify archive records: {exc}"
    return error_envelope(code, message, provenance(url, OWNER), retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        if meta["pages"]:
            print("Page {page} of {pages} | {returned} of {total} records".format(**meta))
        if "online_total" in meta:
            print("Online flags across search:", meta["online_total"], "of", meta["all_total"])
        print(meta["warning"])
        for row in data["results"]:
            print(row["title"], row["year"] or "year unknown", row["reference_number"], row["media_type"],
                  "online flag " + str(row["available_online"]), row["url"], sep=" | ")
            if row["other_title"]:
                print("Other title:", row["other_title"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
