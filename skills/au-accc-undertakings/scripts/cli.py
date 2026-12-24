#!/usr/bin/env python3
"""Read ACCC Section 87B undertakings and attachment links."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Australian Competition and Consumer Commission"
HOST = "www.accc.gov.au"
ROOT = "https://" + HOST
PATH = "/public-registers/undertakings-registers/section-87b-undertakings-register"
SOURCE = ROOT + PATH
SEARCH = ROOT + "/public-registers/browse-public-registers"
CREDIT = "Based on ACCC data © Commonwealth of Australia"
WARNING = ("A search match may mention a third party. Keep variations and related entries separate. "
           "Missing dates and documents are unknown. Check the original terms. No finding of liability, "
           "current enforceability or compliance is inferred.")
ENTRY = (r"/public-registers/(?:undertakings-registers/(?:section-87b-undertakings-register/)?"
         r"|browse-public-registers/)[a-z0-9][a-z0-9-]{0,254}")
FILTERS = {"f[0]": "type:acccgov_undertaking", "f[1]": "acccgov_undertaking_type:509"}
SIZE = 20


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--query", help="ACCC full-text search")
    group.add_argument("--entry", help="entry URL from a search result")
    parser.add_argument("--page", type=int, help="result page starting at 1")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.entry is not None:
        if args.page is not None or not re.fullmatch(re.escape(ROOT) + ENTRY, args.entry):
            raise InvalidInput("Use the full ACCC entry URL alone, without a page number")
        return args.entry, args
    if args.page is None:
        args.page = 1
    if not 1 <= args.page <= 10000:
        raise InvalidInput("Page must be between 1 and 10000")
    params = FILTERS.copy()
    if args.query is not None:
        args.query = args.query.strip()
        if not 1 <= len(args.query) <= 128 or not args.query.isprintable() or not any(c.isalnum() for c in args.query):
            raise InvalidInput("Enter up to 128 printable characters including letters or digits")
        params["query"] = args.query
    if args.page > 1:
        params["page"] = args.page - 1
    return SEARCH + "?" + urlencode(params), args


def plain(value):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", value)).split())


def dated(fragment, short=False, future=False):
    (stamp, text), = re.findall(r'<time datetime="([0-9-]{10})T[^"]+"[^>]*>(.*?)</time>', fragment, re.S)
    day = datetime.strptime(plain(text), "%d %b %Y" if short else "%d %B %Y").date()
    if day.isoformat() != stamp or not future and day > datetime.now(timezone.utc).date() + timedelta(days=1):
        raise ValueError("conflicting or unexpected dates")
    return stamp


def card(article):
    title, = re.findall(r'<div class="accc-card__title">(.*?)</div>', article, re.S)
    (path, heading), = re.findall(fr'<a href="({ENTRY})"[^>]*>(.*?)</a>', title, re.S)
    has_date = "field--name-field-acccgov-pub-reg-date" in article
    if not plain(heading) or not has_date and ("<footer" in article or "<time" in article):
        raise ValueError("missing title or register date")
    return dict(title=plain(heading), undertaking_date=dated(article) if has_date else None, entry_url=ROOT + path)


def search(document, main, args):
    main = re.sub(r"<!--.*?-->", "", main, flags=re.S)
    echo, = re.findall(r'<input [^>]*name="query" value="([^"]*)"', main)
    for name, value in FILTERS.items():
        if main.count(f'name="{name}" value="{value}"') != 1:
            raise ValueError("ACCC filters not confirmed")
    if html.unescape(echo) != (args.query or ""):
        raise ValueError("query was not applied")
    cards = re.findall(r'<article class="accc-card\b.*?</article>', main, re.S)
    empty = re.findall(r'<(?:div|p) class="view-empty">\s*(?:<p>)?\s*No public registers found\.', main)
    if empty:
        empty_page.check(document, region=main, notice="No public registers found.", query=args.query)
        counts = re.findall(r'class="accc-search-performance">([^<]+)<', main)
        if (len(empty) != 1 or cards or "accc-card__title" in main or "page-link" in main
                or (counts != ["0 results, showing 0 to 0"] and "accc-search-performance" in main)):
            raise ValueError("conflicting register result count")
        if args.page != 1:
            raise InvalidInput("Page outside matching register results")
        return [], 0, 1
    counts, = re.findall(r'class="accc-search-performance">([0-9,]+) results?, showing ([0-9,]+) to ([0-9,]+)<', main)
    total, start, end = [int(x.replace(",", "")) for x in counts]
    page = args.page
    if page > 1 and start > total:
        raise InvalidInput("Page outside matching register results")
    if (start != SIZE * (page - 1) + 1 or end != min(total, page * SIZE) or end < start
            or end - start + 1 != len(cards) or main.count('class="accc-card__title"') != len(cards)):
        raise ValueError("page or entry counts disagree")
    if end == total:
        empty_page.no_next_page(document)
    rows = [card(article) for article in cards]
    if len({r["entry_url"] for r in rows}) != len(rows):
        raise ValueError("duplicate entry link")
    return rows, total, page


def detail(document, main, url):
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', document)
    heading, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", document, re.S)
    if canonical != url or not plain(heading) or "</article>" not in main:
        raise ValueError("unverified entry")
    sections = re.split(r'<h3 class="field__label">(.*?)</h3>', main, flags=re.S)
    fields = {}
    register_fields = main.split('field--name-field-acccgov-trader ', 1)[0]
    labels = re.split(r'<h3 class="field__label">(.*?)</h3>', register_fields, flags=re.S)
    for key, block in zip(labels[1::2], labels[2::2]):
        if key in ("Undertaking date", "Undertaking end date", "Undertaking type",
                   "Section", "Industry", "Reference number"):
            values = re.findall(r'<div class="field__item">(.*?)</div>', block, re.S)
            if key in fields or not values or not all(plain(v) for v in values):
                raise ValueError("changed or missing undertaking fields")
            fields[key] = values
    if [plain(x) for x in fields["Undertaking type"]] != ["s.87B undertaking"]:
        raise ValueError("not a verified Section 87B undertaking")
    stamp = None
    if "Undertaking date" in fields:
        start, = fields["Undertaking date"]
        stamp = dated(start, short=True)
    end_date = None
    if "Undertaking end date" in fields:
        end, = fields["Undertaking end date"]
        end_date = dated(end, short=True, future=True)
        if stamp and end_date < stamp:
            raise ValueError("end predates undertaking")
    if main.count('field--type-datetime') != bool(stamp) + bool(end_date):
        raise ValueError("unexpected date field")
    files = []
    if "Attachments" in sections[1::2]:
        panel, = [v for k, v in zip(sections[1::2], sections[2::2]) if k == "Attachments"]
        panel = panel.split("</article>")[0]
        links = re.findall(r'<a href="([^"]+)"[^>]*>(.*?)</a>', panel, re.S)
        if not links or len(links) != panel.count('class="accc-document-title"'):
            raise ValueError("incomplete attachments")
        for path, content in links:
            title, = re.findall(r'<span class="accc-document-title">(.*?)</span>', content, re.S)
            path = html.unescape(path)
            if not path.startswith("/system/files/") or not plain(title):
                raise ValueError("unverified attachment")
            files.append(dict(title=plain(title), url=ROOT + path))
    if main.count("field--name-field-acccgov-file-attachments") != bool(files):
        raise ValueError("attachment section changed")
    row = dict(title=plain(heading), entry_url=url, undertaking_date=stamp, end_date=end_date,
               attachments=files or None)
    for field in ("Section", "Industry", "Reference number"):
        row[field.lower().replace(" ", "_")] = [plain(x) for x in fields.get(field, [])] or None
    return [row], 1, 1


def run(argv):
    url = SOURCE
    try:
        url, args = query(argv)
        document = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=2000000, same_page=True)
        if "</html>" not in document or "\ufffd" in document:
            raise ValueError("incomplete register")
        main, = re.findall(r"<main\b[^>]*>(.*?)</main>", document, re.S)
        if args.entry:
            rows, total, page = detail(document, main, url)
        else:
            rows, total, page = search(document, main, args)
        pages = (total + SIZE - 1) // SIZE
        latest = max((r["undertaking_date"] for r in rows if r["undertaking_date"]), default=None)
        meta = provenance(url, OWNER, licence="CC BY 4.0 with exceptions", latest_data=latest)
        meta["unknown_dates"] = sum(r["undertaking_date"] is None for r in rows)
        meta.update(date_basis="latest undertaking date on returned page", page=page, pages=pages, total=total,
                    returned=len(rows), next_page=page + 1 if page < pages else None, paging_finished=page >= pages,
                    attribution=CREDIT, warning=WARNING)
        if not rows:
            meta["warning"] += " No undertakings listed for this search. Current legal status is unknown."
        return result_envelope(rows, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply) and exc.status == 404:
            return error_envelope(2, "Entry not found. Check the register.", provenance(url, OWNER))
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify ACCC undertaking page. {exc}", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{CREDIT} · page {meta['page']}/{meta['pages']} · {meta['returned']} of {meta['total']} entries")
        print(meta["warning"])
        for row in data["results"]:
            print(f"{row['title']} · {row['undertaking_date'] or 'date unknown'} · {row['entry_url']}")
            if "section" in row:
                print("End date", row["end_date"] or "unknown")
                for key in ("reference_number", "section", "industry"):
                    print(key, " | ".join(row[key] or ["unknown"]))
                if not row["attachments"]:
                    print("Attachments unknown")
                for item in row["attachments"] or []:
                    print(item["title"], item["url"])
        print(f"Retrieved {meta['retrieved_at']} · {meta['source_url']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
