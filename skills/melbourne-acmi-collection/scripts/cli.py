#!/usr/bin/env python3
"""Read one ACMI work or one page of ranked title results."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "api.acmi.net.au"
API = f"https://{HOST}/"
SIZE = 10
LICENCE = "ACMI collection metadata CC0. Rights in works and media separate."
NOTICE = ("ACMI cautions Aboriginal and Torres Strait Islander people that records may name deceased people. "
          "Production dates are catalogue statements. Record update times unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Unreadable catalogue text")
    return value.strip()


def optional(value):
    return None if value is None or isinstance(value, str) and not value.strip() else text(value)


def search_title(value, *, fold=False):
    # ACMI indexes Muriel's as one token. Removing the apostrophe loses that hit.
    value = re.sub("[`´ʻʼ‘’‛′＇]", "'", html.unescape(value))
    value = re.sub("[‐-―−]", "-", value)
    chars = []
    latin = False
    for c in unicodedata.normalize("NFD", value):
        if unicodedata.category(c) == "Cf" or (fold and latin and unicodedata.combining(c)):
            continue
        latin = unicodedata.name(c, "").startswith("LATIN ")
        chars.append(c)
    normal = unicodedata.normalize("NFC", "".join(chars))
    return " ".join(normal.split()).strip("\"'“”").strip()


def credits(item):
    # Keep ACMI's role and ordering rather than guessing roles from a byline.
    result = []
    incomplete = False
    for key in ("creators_primary", "creators_other"):
        people = item.get(key)
        if people is None:
            continue
        if not isinstance(people, list):
            incomplete = True
            continue
        for credit in people:
            try:
                result.append(dict(name=text(credit["name"]), role=optional(credit.get("role")),
                                   primary=key == "creators_primary"))
            except (TypeError, KeyError, ValueError):
                incomplete = True
    return result, incomplete


def record(item):
    if item["unpublished"] is not False or item["record_type"] not in ("work", "group"):
        raise ValueError("Unverified public work")
    wid = item["id"]
    if type(wid) is not int or wid <= 0:
        raise ValueError("Invalid work identifier")
    slug = text(item["slug"])
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", slug):
        raise ValueError("Invalid catalogue slug")
    dates = item["production_dates"]
    if not isinstance(dates, list):
        raise ValueError("Changed production dates")
    for entry in dates:
        if (not isinstance(entry, dict) or not any(entry.get(k) for k in ("date", "from_year", "to_year"))
                or any(v is not None and (not isinstance(v, str) or "\ufffd" in v) for v in entry.values())):
            raise ValueError("Unverified production date")
    people, incomplete = credits(item)
    return dict(id=wid, acmi_id=optional(item["acmi_id"]), title=text(item["title"]),
                type=optional(item["type"]), record_type=item["record_type"],
                creator_credit=optional(item["creator_credit"]), headline_credit=optional(item["headline_credit"]),
                credits=people, credits_incomplete=incomplete, production_dates=dates,
                url=f"https://www.acmi.net.au/works/{wid}--{slug}/",
                api_url=f"{API}works/{wid}/")


def params(title, page):
    return dict(query=title, field="title", resource="works", size=str(SIZE), page=str(page))


def check_link(value, title, page, destination=False):
    # The API currently supplies HTTP links even on the final page. Never follow them.
    link = urlsplit(text(value))
    schemes = ("https",) if destination else ("http", "https")
    if (link.scheme not in schemes or link.netloc != HOST or link.path.removesuffix("/") != "/search"
            or sorted(parse_qsl(link.query, keep_blank_values=True)) != sorted(params(title, page).items())):
        raise ValueError("Mismatched search page")


def search(data, title, page):
    if "error" in data:
        raise ValueError("Catalogue reported a search error")
    total, items = data["count"], data["results"]
    if type(total) is not int or total < 0 or not isinstance(items, list):
        raise ValueError("Missing search count or list")
    if page > 1:
        check_link(data["previous"], title, page - 1)
    elif data["previous"] is not None:
        raise ValueError("Unexpected previous page")
    start = (page - 1) * SIZE
    expected = min(SIZE, max(0, total - start))
    if data["next"] is not None or start + SIZE < total:
        check_link(data["next"], title, page + 1)
    if len(items) > expected:
        raise ValueError("Inconsistent result count")
    if not total and page == 1:
        if (set(data) != {"count", "results", "previous", "next", "max_score", "took"}
                or data["next"] is None or data["max_score"] is not None
                or type(data["took"]) is not int or data["took"] < 0):
            raise ValueError("Unverified empty catalogue response")
        return [], 0, 0
    if not expected:
        raise Invalid("No matching titles" if not total else "Page outside reported results")
    if not items:
        raise ValueError("Empty page despite reported matches")
    return items, total, expected - len(items)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--title", help="Ranked title search across the ACMI works index")
    mode.add_argument("--id", help="Numeric work ID from a search result")
    spelling = parser.add_mutually_exclusive_group()
    spelling.add_argument("--literal", action="store_true", help="Use the supplied title spelling only")
    spelling.add_argument("--folded", action="store_true", help="Search without Latin accents or macrons")
    parser.add_argument("--page", type=int, help="Title results page, starting at 1")
    parser.add_argument("--json", action="store_true")
    url = API

    def meta():
        return provenance(url, "ACMI", licence=LICENCE)

    def fetch():
        return nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=4_000_000,
                                   accept="application/json,*/*", expect_json=True)

    def ranked(query, number):
        nonlocal url
        url = API + "search/?" + urlencode(params(query, number))
        body, _, final = fetch()
        check_link(final, query, number, destination=True)
        return search(json.loads(body.decode("utf-8")), query, number)

    try:
        args = parser.parse_args(argv)
        page = 1 if args.page is None else args.page
        if args.title is not None:
            title = args.title.strip() if args.literal else search_title(args.title, fold=args.folded)
            folded = title if args.literal or args.folded else search_title(args.title, fold=True)
            if not 1 <= page <= 1000 or not 1 <= len(title) <= 150 or not any(c.isalnum() for c in title):
                raise Invalid("Use page 1 to 1000 and a title up to 150 characters including a letter or digit")
            # The index distinguishes Pokémon from Pokemon. Only a verified
            # zero on page one allows switching rankings, even on later pages.
            if title != folded and 1 <= len(folded) <= 150 and any(c.isalnum() for c in folded):
                items, total, missing = ranked(title, 1)
                if total == 0:
                    items, total, missing = ranked(folded, page)
                elif page != 1:
                    items, total, missing = ranked(title, page)
            else:
                items, total, missing = ranked(title, page)
        else:
            if args.literal or args.folded:
                raise Invalid("Spelling options require --title")
            if args.page is not None or not re.fullmatch(r"[1-9][0-9]{0,11}", args.id):
                raise Invalid("Use --id with a positive numeric work ID and no page")
            url = API + "works/" + args.id + "/"
            body, _, final = fetch()
            if final.removesuffix("/") != url.removesuffix("/"):
                raise ValueError("Wrong work destination")
            data = json.loads(body.decode("utf-8"))
            if data["id"] != int(args.id):
                raise ValueError("Wrong work returned")
            items, total, missing = [data], 1, 0
        ids = Counter(r["id"] for r in items if isinstance(r, dict) and type(r.get("id")) is int)
        rows, skipped = [], []
        for pos, item in enumerate(items, 1):
            try:
                row = record(item)
                if ids[row["id"]] != 1:
                    raise ValueError("Repeated work ID")
                rows.append(row)
            except (KeyError, ValueError, TypeError) as exc:
                skip = dict(position=pos, reason=str(exc) if isinstance(exc, ValueError) else "Invalid record")
                if isinstance(item, dict) and item.get("unpublished") is False:
                    if type(item.get("id")) is int and item["id"] > 0:
                        skip["id"] = item["id"]
                    if isinstance(item.get("title"), str) and item["title"].strip() and "\ufffd" not in item["title"]:
                        skip["title"] = item["title"].strip()
                skipped.append(skip)
        if items and not rows:
            raise ValueError("No verifiable public works on this page")
        complete = page == 1 and len(items) == total
        details = meta()
        details.update(notice=NOTICE, total=total, page=page, returned=len(rows), listed=len(items),
                       missing_count=missing, skipped=skipped, skipped_count=len(skipped),
                       next_page=page + 1 if page * SIZE < total and page < 1000 else None,
                       paging_complete=complete, partial=not complete or bool(skipped))
        if any(row["credits_incomplete"] for row in rows):
            details["partial"] = True
            details["notice"] += " Some individual credits were unreadable."
        if not total:
            details["notice"] += " None listed. Collection coverage unknown."
        return result_envelope(rows, details)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        if exc.status == 404 and not exc.limited and url.startswith(API + "works/"):
            return error_envelope(2, "Work ID not found", meta())
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify ACMI record or search page ({exc})", meta())


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(m["source_url"], doc["error"]["message"], file=sys.stderr)
    else:
        print(m["notice"])
        print(m["source_url"], "retrieved", m["retrieved_at"], LICENCE)
        print("Page {page} | {returned} of {total} | partial {partial} | next {next_page}".format(**m))
        if m["skipped"] or m["missing_count"]:
            print("Skipped", m["skipped_count"], m["skipped"], "missing", m["missing_count"])
        for r in doc["results"]:
            print(r["id"], r["acmi_id"] or "unknown", r["title"], r["record_type"], r["type"] or "unknown", sep=" | ")
            print(" ", r["creator_credit"] or "unknown", "|", r["headline_credit"] or "unknown")
            if r["credits_incomplete"]:
                print("  Incomplete credits")
            for credit in r["credits"]:
                print(" ", "Primary" if credit["primary"] else "Other", credit["role"] or "role unknown", credit["name"], sep=" | ")
            print(" ", json.dumps(r["production_dates"], ensure_ascii=False), r["url"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
