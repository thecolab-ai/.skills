#!/usr/bin/env python3
"""Browse published NSW Caselaw decisions for one citation year."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "NSW Caselaw"
HOST = "www.caselaw.nsw.gov.au"
ROOT = f"https://{HOST}"
URL = ROOT + "/browse/list"
SYDNEY = ZoneInfo("Australia/Sydney")
SIZE = 50
# Values from the public Browse form, checked against each returned citation.
COURTS = {
    "NSWSC": ("courts", "54a634063004de94513d8281"),
    "NSWCA": ("courts", "54a634063004de94513d8278"),
    "NSWCCA": ("courts", "54a634063004de94513d8279"),
    "NSWDC": ("courts", "54a634063004de94513d827c"),
    # Commissioners and judges share a citation code but have separate browse IDs.
    "NSWLEC": ("courts", ("54a634063004de94513d827f", "54a634063004de94513d8286")),
    "NSWCATAP": ("tribunals", "54a634063004de94513d828d"),
    "NSWCATCD": ("tribunals", "54a634063004de94513d828b"),
}
COURT_NAMES = {
    "supreme court": "NSWSC",
    "court of appeal": "NSWCA",
    "court of criminal appeal": "NSWCCA",
    "district court": "NSWDC",
    "land and environment court": "NSWLEC",
    "ncat appeal panel": "NSWCATAP",
    "ncat consumer and commercial division": "NSWCATCD",
}
NOTE = ("Unofficial NSW Caselaw listing. Check revisions and publication restrictions before reuse. "
        "Link by citation only. Totals include withheld rows. Coverage beyond this index is unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def court_code(value):
    name = plain(value).replace("&", "and")
    return COURT_NAMES.get(name, name.replace(" ", "").upper())


def label(record, key):
    value = record[key]
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value or "<" in value:
        raise ValueError(f"Invalid NSW Caselaw field {key}")
    return value.strip()


def timestamp(value):
    if type(value) is not int:
        raise ValueError("Invalid NSW Caselaw timestamp")
    return datetime.fromtimestamp(value / 1000, SYDNEY)


def is_public(item):
    return (isinstance(item, dict) and item.get("restricted") is False
            and item.get("publicationStatus") == "PUBLISHED")


def parse(data, year, court, page):
    if not isinstance(data, dict):
        raise ValueError("Missing NSW Caselaw page")
    total = data["totalElements"]
    items = data["searchableDecisions"]
    pages = data["totalPages"]
    start = (page - 1) * SIZE
    if ("error" in data or data.get("timed_out")
            or type(data["number"]) is not int or type(data["size"]) is not int
            or type(total) is not int or total < 0 or type(pages) is not int or pages != (total + SIZE - 1) // SIZE
            or data["number"] != page - 1 or data["size"] != SIZE or not isinstance(items, list)
            or len(items) != max(0, min(SIZE, total - start))):
        raise ValueError("Incomplete or inconsistent NSW Caselaw page")
    order = data["sort"]
    if (not isinstance(order, list) or not order or order[0]["direction"] != "DESC"
            or order[0]["property"] != "decisionDate"):
        raise ValueError("Unexpected decision order")
    if pages and page > pages:
        raise InputError(f"Page must be between 1 and {pages}")

    rows, skipped = [], []
    omitted = 0
    # A duplicate makes even the first link ambiguous. Count only public IDs.
    links = Counter(item["id"].strip() for item in items
                    if is_public(item) and isinstance(item.get("id"), str))
    for position, item in enumerate(items, start + 1):
        # Never inspect identity, title, dates or citation without both public flags.
        if not isinstance(item, dict):
            skipped.append(f"row {position}")
            continue
        if item.get("restricted") is True or item.get("publicationStatus") == "RESTRICTED":
            omitted += 1
            continue
        if not is_public(item):
            skipped.append(f"row {position} (unverified publication flags)")
            continue
        citation = item.get("mnc")
        citation = citation.strip() if isinstance(citation, str) else ""
        match = re.fullmatch(r"\[([0-9]{4})\]\s+([A-Za-z]+)\s+[0-9]+", citation)
        if not match:
            skipped.append(f"row {position} (invalid citation)")
            continue
        # A conflicting filter can indicate that the whole query was dropped.
        if (int(match[1]) != year or item.get("mncYear") not in (None, year)
                or (court and match[2].upper() != court)):
            raise ValueError("Inconsistent citation, year or court filter")
        try:
            key = label(item, "id")
            if not re.fullmatch(r"[a-f0-9]{24}", key) or links[key] != 1 or item["mncYear"] != year:
                raise ValueError("Invalid decision link or year")
            date = timestamp(item["decisionDate"]).date()
            if date != datetime.strptime(label(item, "decisionDateText"), "%d %B %Y").date():
                raise ValueError("Conflicting decision dates")
            if type(item["amendment"]) is not bool:
                raise ValueError("Invalid amendment flag")
            published = item.get("lastPublishedDate")
            before = item.get("before")
            if not isinstance(before, str) or "<" in before or "\ufffd" in before:
                before = ""
            row = dict(citation=citation, title=label(item, "title"), court=label(item, "courtDisplayName"),
                       decision_date=date.isoformat(), amendment=item["amendment"], url=f"{ROOT}/decision/{key}",
                       before=before.strip() or None,
                       last_published_at=timestamp(published).isoformat() if published is not None else None)
        except (ValueError, KeyError, TypeError, OSError, OverflowError):
            skipped.append(f"row {position} ({citation})")
            continue
        if rows and rows[-1]["decision_date"] < row["decision_date"]:
            raise ValueError("Out of order decision dates")
        rows.append(row)

    note = NOTE
    if skipped:
        note += f" Skipped {len(skipped)} unverifiable entries: " + ", ".join(skipped) + "."
    if pages > 1:
        note += " Partial results, one page only."
    if omitted:
        note += f" Omitted {omitted} restricted entries on this page."
    if not total:
        if (set(data) != {"courtId", "searchableDecisions", "number", "totalElements", "totalPages",
                          "size", "sort", "query", "loadTime"}
                or data["query"] is not None or data["courtId"] is not None
                or type(data["loadTime"]) is not int or data["loadTime"] < 0
                or len(order) != 1 or order[0]["ascending"] is not False):
            raise ValueError("Unexpected empty NSW Caselaw reply")
        if page > 1:
            raise InputError("No indexed decisions listed. Only page 1 is available.")
        note = "No indexed decisions listed. Other coverage unknown. " + NOTE
    elif not rows:
        raise ValueError("No public entries visible on this page. Other pages unknown.")
    return rows, dict(total=total, page=page, total_pages=pages, returned=len(rows), restricted_omitted=omitted,
                      skipped_count=len(skipped), skipped=skipped,
                      first=start + 1 if total else 0, last=start + len(items), paging_complete=pages <= 1,
                      next_page=page + 1 if page < pages else None, note=note)


def fetch_list(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=2_000_000,
                                        accept="application/json,*/*", expect_json=True)
    target = urlsplit(final)
    if (target.scheme != "https" or target.netloc.lower() != HOST
            or target.path.removesuffix("/") != "/browse/list"
            or sorted(parse_qsl(target.query, keep_blank_values=True, strict_parsing=True))
            != sorted(parse_qsl(urlsplit(url).query))):
        raise ValueError("NSW Caselaw redirect changed the search or page")
    return json.loads(raw.decode("utf-8"))


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", type=int, help="citation year from 1999")
    parser.add_argument("--court", type=court_code, choices=list(COURTS), help="court code or name")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if not 1999 <= args.year <= datetime.now(SYDNEY).year or args.page < 1:
            raise InputError("Choose a citation year from 1999 through this year and a positive page")
        query = {}
        if args.court:
            key, value = COURTS[args.court]
            query[key] = value
        query.update(years=args.year, sort="decisionDate,desc", page=args.page - 1, size=SIZE)
        url += "?" + urlencode(query, doseq=True)
        data = fetch_list(url)
        rows, summary = parse(data, args.year, args.court, args.page)
    except (ValueError, KeyError, TypeError, OSError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    meta = provenance(url, OWNER)
    meta.update(summary, citation_year=args.year, court_filter=args.court)
    return result_envelope(rows, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(f"{m['note']}\n{m['source_url']} | retrieved {m['retrieved_at']}")
        if not m["total"]:
            return 0
        print(f"{m['first']}-{m['last']} of {m['total']} | {m['returned']} public | "
              f"page {m['page']} of {m['total_pages']}, next {m['next_page'] or 'none'}")
        for r in data["results"]:
            print(f"\n{r['citation']} | {r['url']}\n{r['title']} | {r['court']}")
            if r["before"]:
                print(f"Before {r['before']}")
            print(f"Decided {r['decision_date']} | amendment flag {r['amendment']} | "
                  f"last published {r['last_published_at'] or 'unknown'}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
