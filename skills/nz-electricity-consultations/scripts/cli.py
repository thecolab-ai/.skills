#!/usr/bin/env python3
"""Read open or past New Zealand Electricity Authority consultations."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch  # noqa: E402

HOST = "www.ea.govt.nz"
BASE = "https://" + HOST
INDEX = BASE + "/projects/consultations/"
OWNER = "Electricity Authority"
LICENCE = "Crown copyright CC BY 4.0 unless otherwise indicated"
NOTE = ("NZ calendar dates. Listing labels only. Check each notice for closing times, "
        "extensions and separate rounds. A submission period may have ended today.")
BATCH = 3
PAGE_SIZE = 5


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


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split())


def today():
    return datetime.now(NZ).date()


def card(fragment, mode):
    if "\ufffd" in html.unescape(fragment):
        raise ValueError("Unreadable card")
    project, = re.findall(r"<h5\b[^>]*>(.*?)</h5>", fragment, re.S)
    title, = re.findall(r"<h3\b[^>]*>(.*?)</h3>", fragment, re.S)
    label, = re.findall(r"<p\b[^>]*>(.*?)</p>", fragment, re.S)
    link, button = re.findall(r'<a\b[^>]*\bhref="([^"]+)"', fragment)
    if (link != button or not re.fullmatch(r"/projects/all/[\w-]+/consultation/[\w-]+/", link)
            or not clean(project) or not clean(title) or fragment.count("View consultation") != 1):
        raise ValueError("Incomplete consultation card")
    prefix = "Submissions open until " if mode == "open" else "Closed: "
    label = clean(label)
    if not label.startswith(prefix):
        raise ValueError("Unknown submission label")
    closing = datetime.strptime(label[len(prefix):], "%d %B %Y").date()
    if mode == "past" and closing > today():
        raise ValueError("Check source for stale or inconsistent closing date")
    return dict(project=clean(project), title=clean(title), closing_label=label,
                closing_date=closing.isoformat(), url=BASE + link)


def parse(page, mode, number, year=None):
    page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", page, flags=re.I | re.S)
    if "</html>" not in page or ">Past consultations</h2>" not in page:
        raise ValueError("Missing or incomplete consultation listing")
    if re.search(r'<(?:title|h1|h2)\b[^>]*>[^<]*(?:unavailable|maintenance|error)|'
                 r'\brole\s*=\s*["\']?alert\b[^>]*>\s*(?:<[^>]+>\s*)*[^<]*'
                 r'\b(?:unavailable|unable to load|error|failed to load|something went wrong)\b', page, re.I):
        raise ValueError("Listing unavailable")
    before, after = page.split(">Past consultations</h2>")
    if mode == "open":
        _, section = before.split(">Open consultations</h2>")
        lead, *pieces = re.split(r"<h5\b[^>]*>Open</h5>", section)
        if "/consultation/" in lead or "<h3" in lead or any(part.count("<h3") > 1 for part in pieces):
            raise ValueError("Cannot separate open cards")
        if "data-load-more" in section or not pieces:
            raise ValueError("Cannot verify open listings")
    else:
        if year:
            choices, = re.findall(r'<select\b[^>]*name="year"[^>]*>(.*?)</select>', after, re.S)
            years = re.findall(r'<option value="([0-9]{4})">', choices)
            if not years:
                raise ValueError("Cannot verify archive year choices")
            if year not in years:
                raise InputError("Choose a listed closing year: " + ", ".join(years))
        section, = re.findall(r'<tbody data-listing="">(.*?)</tbody>', after, re.S)
        row_pattern = r"<tr\b[^>]*>(.*?)</tr>"
        pieces = re.findall(row_pattern, section, re.S)
        if (len(pieces) != len(re.findall(r"<tr\b", section))
                or re.sub(row_pattern, "", section, flags=re.S).strip() or len(pieces) > PAGE_SIZE):
            raise ValueError("Changed archive table")
        if not pieces:
            # Even the last page retains the same static Load more button.
            table = r'<table\b[^>]*>\s*<tbody data-listing="">\s*</tbody>\s*</table>'
            button = r'<button [^>]*data-load-more="" data-next-page="2">Load more</button>'
            if (before.count(">Open consultations</h2>") != 1 or after.count("data-load-more=") != 1
                    or not re.search(table + r'\s*<div class="text-center">\s*' + button, after)
                    or not re.search(r'<input [^>]*name="search"[^>]*data-is-search="True"', after)
                    or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I)
                    or re.search(r"""\brole\s*=\s*["']?alert\b[^>]*>\s*(?:search\s+)?"""
                                 r"""(?:service unavailable|unable to load|temporarily unavailable)""", before, re.I)
                    or "\ufffd" in page
                    or re.search(r"unavailable|unable to load|maintenance|/consultation/|<tr\b", after, re.I)):
                raise ValueError("Unconfirmed empty archive")
    rows, skipped = [], []
    for position, piece in enumerate(pieces, 1):
        try:
            rows.append(card(piece, mode))
        except ValueError:
            title = re.search(r"<h3\b[^>]*>(.*?)</h3>", piece, re.S)
            name = clean(title[1]) if title else ""
            skipped.append(f"page {number} row {position} ({name or 'unknown title'})")
    if year and any(row["closing_date"][:4] != year for row in rows):
        raise ValueError("Archive ignored the requested closing year")
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=["open", "past"])
    parser.add_argument("--search", help="open title/project words or Authority archive keyword")
    parser.add_argument("--literal", action="store_true", help="send the archive keyword as typed")
    parser.add_argument("--year", help="archive closing year, e.g. 2025")
    parser.add_argument("--page", type=int, help="first archive page to fetch")
    parser.add_argument("--json", action="store_true")
    urls = []

    def meta():
        return provenance(urls[0] if urls else INDEX, OWNER, licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        if args.literal and (args.mode != "past" or args.search is None):
            raise InputError("Use --literal with past --search")
        if args.mode == "open" and (args.page is not None or args.year is not None):
            raise InputError("Only past consultations support --page and --year")
        if args.year is not None and not re.fullmatch("[0-9]{4}", args.year):
            raise InputError("Supply a four-digit closing year")
        if args.page is not None and args.page < 1:
            raise InputError("Pages start at 1")
        params = {}
        terms = []
        if args.search is not None:
            word = args.search.strip()
            if not any(c.isalnum() for c in (word if args.literal else plain(word))) or not word.isprintable():
                raise InputError("Supply a keyword")
            if args.mode == "open":
                terms = plain(word).split()
            elif args.literal:
                params["search"] = word
            else:
                # The archive uses literal hyphens in phrases such as levy-funded.
                params["search"] = "-".join(plain(part) for part in re.split("[-\u2010-\u2015\u2212]", word))
        if args.year:
            params["year"] = args.year
        start = args.page or 1
        by_url = {}
        skipped = []
        overlap = previous_size = 0
        next_page = blank_page = None
        blank_search = False
        for number in range(start, start + BATCH):
            url = INDEX if args.mode == "open" else INDEX + "?" + urlencode(dict(params, page=number))
            urls.append(url)
            body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=700_000,
                                                 expect_json=False)
            requested, received = urlsplit(url), urlsplit(final)
            if (received.scheme != "https" or received.netloc != HOST
                    or received.path.removesuffix("/") != requested.path.removesuffix("/")
                    or parse_qs(received.query, keep_blank_values=True, errors="strict")
                    != parse_qs(requested.query, keep_blank_values=True, errors="strict")):
                raise ValueError("Redirect changed the requested page or search")
            batch, rejected = parse(body.decode("utf-8-sig"), args.mode, number, args.year)
            skipped.extend(rejected)
            # Paging depends on source rows, including unparseable cards.
            size = len(batch) + len(rejected)
            if not size:
                if previous_size == PAGE_SIZE:
                    blank_page = next_page = number
                elif not previous_size and (start > 1 or "search" not in params):
                    raise ValueError(f"Unconfirmed empty archive page {number}")
                blank_search = not previous_size
                break
            if previous_size and previous_size < PAGE_SIZE:
                raise ValueError("Short archive page before more entries")
            previous_size = size
            if len({r["url"] for r in batch}) != len(batch):
                raise ValueError("Duplicate consultation on one page")
            before = len(by_url)
            for row in batch:
                if row["url"] in by_url:
                    if by_url[row["url"]] != row:
                        raise ValueError("Conflicting consultation records")
                    overlap += 1
                by_url[row["url"]] = row
            if batch and len(by_url) == before:
                raise ValueError("Repeated archive page")
            if args.mode == "open":
                break
        else:
            next_page = start + BATCH
        rows = list(by_url.values())
        if terms:
            rows = [r for r in rows if all(t in plain(r["project"] + " " + r["title"]) for t in terms)]
        if skipped and not rows:
            raise ValueError("No verified match in partial listing. Skipped " + ", ".join(skipped))
        if terms and by_url and not rows:
            raise InputError("No matching title or project in the open listing")
        complete = start == 1 and next_page is None and not overlap and not skipped and not blank_search
        note = NOTE
        if terms:
            note += " Filtered by open title and project. Total counts matches only."
        if skipped:
            note += f" Partial results. Skipped {len(skipped)}: " + ", ".join(skipped)
        if blank_page is not None:
            note += f" Archive page {blank_page} was blank after a full page. Partial results, total unknown."
        if blank_search:
            note += (" No entries shown, unverified. The Authority serves the same blank table for no matches "
                     "and for a list that failed to load. Total unknown. Check the Authority.")
        if args.mode == "open":
            expired = [r["title"] for r in rows if r["closing_date"] < today().isoformat()]
            if expired:
                note += " Listed as open but past the closing date: " + ", ".join(expired)
        if overlap:
            note += (f" Archive pages overlap. Duplicate entries removed {overlap}. "
                     "Partial results, other entries may have been skipped.")
        return result_envelope(rows, dict(meta(), listing=args.mode, source_pages=urls, first_page=start,
                                          next_page_to_check=next_page, returned=len(rows), overlap_count=overlap, note=note,
                                          skipped=skipped, skipped_count=len(skipped),
                                          paging_complete=complete, total=len(rows) if complete else None,
                                          latest_data=max((r["closing_date"] for r in rows), default=None)))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify Electricity Authority consultations: {exc}", meta())


def main(argv):
    data = lookup(argv)
    info = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], info["source_url"], file=sys.stderr)
    else:
        scope = "complete listing" if info["paging_complete"] else "partial listing, total unknown"
        print(info["returned"], info["listing"], "consultations |", scope)
        if info["next_page_to_check"]:
            print("Check for more with --page", info["next_page_to_check"])
        print(info["note"])
        for row in data["results"]:
            print(row["project"], row["title"], row["closing_label"], row["url"], sep=" | ")
        print(OWNER, LICENCE, "retrieved", info["retrieved_at"], *info["source_pages"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
