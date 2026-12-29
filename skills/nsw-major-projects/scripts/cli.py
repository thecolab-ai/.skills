#!/usr/bin/env python3
"""Read NSW Major Projects exhibition listings and their advertised dates."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.planningportal.nsw.gov.au"
PATH = "/major-projects/projects"
SOURCE = ROOT + PATH + "?status=Exhibition"
OWNER = "NSW Department of Planning, Housing and Infrastructure"
CREDIT = "NSW Crown Copyright – Department of Planning and Environment. CC BY 3.0 Australia for NSW Crown content unless stated otherwise."
NOTE = ("Published exhibition dates only. Submission availability and directory update time unknown. "
        "Listings may move between requests.")
CASE = r'<div class="field field-field-case-id [^"]*">([^<]+)</div>'
SIZE = 9


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, timeout=12, max_bytes=3000000,
                                        allowed_hosts={"www.planningportal.nsw.gov.au"})
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.netloc != expected.netloc
            or actual.path.removesuffix("/") != expected.path
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) !=
               sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Redirect changed the requested page or filters")
    page = raw.decode("utf-8")
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete portal page")
    if expected.path == PATH and re.search(r'<option value="(?!All"|Exhibition")[^"]*" selected="selected">', page):
        raise ValueError("Unexpected additional project filter")
    return page


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def optional(pattern, page):
    values = re.findall(pattern, page, re.S)
    if len(values) == 1:
        return " ".join(html.unescape(values[0]).split()) or None
    return None


def one(pattern, page):
    matches = re.findall(pattern, page, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or repeated portal field")
    match = matches[0]
    value = " ".join(html.unescape(match).split())
    if not value:
        raise ValueError("Empty project field")
    return value


def visible_markup(page):
    return re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)


def div_body(fragment):
    """Bound fields to the opening div just consumed, including nested divs."""
    depth = 1
    for tag in re.finditer(r"<(/?)div\b[^>]*>", fragment, re.I):
        depth += -1 if tag[1] else 1
        if depth == 0:
            return fragment[:tag.start()]
    raise ValueError("Unclosed project panel")


def listing(page, index):
    page = visible_markup(page)
    if '<option value="Exhibition" selected="selected">Exhibition</option>' not in page:
        raise ValueError("Cannot verify Exhibition filter")
    if "<p>No records available</p>" in page:
        # Beyond the last page the portal keeps the nonzero count and pager.
        if index and "Showing:" in page and "card__" not in page and "field-case-id" not in page:
            total = int(one(r"Showing: (\d+) results?\b", page))
            if 0 < total <= index * SIZE:
                raise InputError("Offset beyond current results")
        # The portal leaves the count and grid blank on an empty search.
        panel = re.search(
            r'<div class="form__item form__item--meta">\s*</div>\s*'
            r'<button [^>]*id="filter-dialog-toggle">Filter Results</button>\s*'
            r'<div class="form__item js-sort-filter-copy">\s*</div>\s*</div>\s*'
            r'<div class="spacing--top-m spacing--bottom-xl">\s*</div>\s*'
            r'<p>No records available</p>\s*'
            r'(?:<h2 class="visually-hidden">Pagination</h2>\s*'
            r'<nav class="pager nsw-pagination" role="navigation" aria-label="Pagination">\s*</nav>\s*)?'
            r'(?:</div>\s*)*(?:<button [^>]*class="[^"]*nsw-back-to-top[^"]*">\s*</button>\s*)?</main>',
            page, re.S)
        if (not panel or re.search(r"maintenance|temporarily unavailable|unable to load", page, re.I)
                or page.count("<p>No records available</p>") != 1
                or re.search(r"""Showing:|pager__|field-case-id|rel\s*=\s*['"]?next\b|card__|class="card |/major-projects/projects/""",
                             page, re.I)):
            raise ValueError("Inconsistent empty exhibition listing")
        if index:
            raise InputError("Offset beyond current results")
        return 0, []
    total = int(one(r"Showing: (\d+) results?\b", page))
    if not total:
        raise ValueError("Unverified zero exhibition count")
    if index and index * SIZE >= total:
        raise InputError("Offset beyond current results")
    if total > SIZE:
        current = int(one(r'aria-current="page">(\d+)</li>', page))
        if current != index + 1:
            raise ValueError("Unexpected portal page")
    forward = (index + 1) * SIZE < total
    if forward != ('class="pager__next"' in page):
        raise ValueError("Inconsistent next-page marker")
    if forward:
        link = one(r'class="pager__next">\s*<a href="([^"]+)"', page)
        if link != f"?status=Exhibition&page={index+1}":
            raise ValueError("Unexpected next page link")
    cards = page.split('<div class="card ">')[1:]
    if len(cards) != min(SIZE, total - index * SIZE):
        raise ValueError("Incomplete project listing")
    rows = []
    for card in cards:
        row = {}
        try:
            card = div_body(card)
            row["number"] = one(CASE, card)
            row["url"] = ROOT + one(r'href="(/major-projects/projects/[a-z0-9_-]+)"', card)
            row["project"] = one(r'<h3 class="card__title">([^<]+)</h3>', card)
            row["stage"] = one(r'<div class="tag tag--[^"]+ tag--fixed">([^<]+)</div>', card)
            if row["stage"] != "Exhibition":
                raise ValueError("Unexpected project stage")
            row["assessment"] = one(r'field-field-case-type [^"]*">([^<]+)</div>', card)
            row["council"] = one(r'<span class="card__sub">([^<]+)</span>', card)
            location = optional(r'<span class="icon icon--pin"></span>([^<]+)</div>', card)
            # Some multi-street listings contain a second, title-cased entity.
            row["location"] = location.replace("&Amp;", "&") if location else None
        except ValueError as exc:
            row["reason"] = str(exc)
        rows.append(row)
    return total, rows


def detail(page, row, zone, today):
    page = visible_markup(page)
    main = div_body(page.partition('class="project__details"')[2]).partition('id="url"')[0]
    if (one(r'<link rel="canonical" href="([^"]+)"', page) != row["url"]
            or not plain(row["project"]) or plain(one(r'<h1>([^<]+)</h1>', page)) != plain(row["project"])
            or one(r'<div class="tag tag--red tag--fixed">([^<]+)</div>\s*<h1>', page) != row["stage"]
            or one(r'<b>Application Number</b>\s*<div>' + CASE, main) != row["number"]):
        raise ValueError("Project page does not match listing")
    blocks = re.findall(r"<b>Exhibition Start-End Date\s*</b>\s*<div>(.*?)</div>", main, re.S)
    if len(blocks) != 1:
        raise ValueError("Missing or repeated exhibition period")
    block = blocks[0]
    tag = r'<time datetime="(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)">(\d\d/\d\d/\d{4})</time>'
    dates = re.fullmatch(r"\s*" + tag + r"\s*-\s*" + tag + r"\s*", block)
    if not dates:
        raise ValueError("Missing or changed exhibition dates")
    days = []
    for i in (1, 3):
        stamp = datetime.fromisoformat(dates[i].replace("Z", "+00:00")).astimezone(zone)
        if stamp.strftime("%d/%m/%Y") != dates[i + 1]:
            raise ValueError("Sydney date differs from displayed date")
        days.append(stamp.date())
    start, end = days
    if not start <= today <= end:
        raise ValueError(f"Exhibition listing outside advertised dates for {row['number']}")
    development = optional(r'<b>Development Type</b>\s*<div>\s*<div class="field field-field-development [^"]*">'
                           r'([^<]+)</div>', main)
    parent = optional(r'<b>Main Project</b>\s*<div>([^<]+)</div>', main)
    return dict(row, start_date=start.isoformat(), end_date=end.isoformat(),
                development_type=development, main_project_number=parent)


def search(args):
    zone = ZoneInfo("Australia/Sydney")
    today = datetime.now(zone).date()
    index, start = divmod(args.offset, SIZE)
    url = SOURCE + f"&page={index}"
    total, rows = listing(fetch(url), index)
    if args.offset and args.offset >= total:
        raise InputError("Offset beyond current results")
    pages = [url]
    if start + args.limit > len(rows) and args.offset + len(rows) - start < total:
        pages.append(SOURCE + f"&page={index+1}")
        try:
            more_total, more = listing(fetch(pages[-1]), index + 1)
        except InputError as exc:
            raise ValueError("Missing next exhibition page") from exc
        if more_total != total:
            raise ValueError("Portal total changed during lookup")
        rows.extend(more)
    for field in ("number", "url"):
        values = [r[field] for r in rows if field in r]
        if len(set(values)) != len(values):
            raise ValueError("Repeated project in portal results")
    selected = rows[start:start+args.limit]
    if len(selected) != min(args.limit, total - args.offset):
        raise ValueError("Incomplete exhibition results")
    results, skipped = [], []
    for offset, row in enumerate(selected, args.offset):
        try:
            if "reason" in row:
                raise ValueError(row["reason"])
            results.append(detail(fetch(row["url"]), row, zone, today))
        except (ValueError, nzfetch.UnexpectedReply) as exc:
            if isinstance(exc, nzfetch.UnexpectedReply) and (
                    getattr(exc, "status", None) not in (404, 410)
                    or getattr(exc, "asked_to_wait", False) or getattr(exc, "retry_after", None)):
                raise
            skipped.append(dict(offset=offset, number=row.get("number"), url=row.get("url"),
                                reason=str(exc)))
    after = args.offset + len(selected)
    meta = provenance(url, OWNER, licence=CREDIT)
    meta.update(total=total, returned=len(results), offset=args.offset, pages=pages,
                next_offset=after if after < total else None, paging_complete=after == total,
                consumed=len(selected), partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                timezone="Australia/Sydney", warning=("Partial results. " if skipped else "") + NOTE)
    if not total:
        meta["warning"] = "No projects listed on exhibition. Check the portal for current opportunities. " + NOTE
    elif not results:
        return error_envelope(6, "No verified projects. " + skipped[0]["reason"], meta)
    return result_envelope(results, meta)


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--offset", type=int, default=0, help="number of listings to skip")
    parser.add_argument("--limit", type=int, default=3, help="projects to verify (1–3)")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if not 1 <= args.limit <= 3 or not 0 <= args.offset < 10000:
            raise InputError("Use a limit of 1–3 and a non-negative offset below 10000")
        return search(args)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(SOURCE, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(SOURCE, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify NSW exhibitions: {exc}", provenance(SOURCE, OWNER))


def main(argv):
    data = query(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("NSW exhibitions | {returned} of {total} | offset {offset} | next {next_offset}".format(**meta))
        print(meta["warning"])
        if meta["skipped_count"]:
            print("Skipped", meta["skipped_count"], "of", meta["consumed"], "requested listings")
            for item in meta["skipped"]:
                print("Offset", item["offset"], item["number"] or "unknown case", item["reason"])
        for row in data["results"]:
            print("{number} | {project} | {council} | {assessment}".format(**row))
            for key, label in (("location", "Location"), ("development_type", "Development type"),
                               ("main_project_number", "Main project")):
                if row[key]:
                    print(label, row[key], sep=" — ")
            print("Sydney dates", row["start_date"], "to", row["end_date"], row["url"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"], CREDIT)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
