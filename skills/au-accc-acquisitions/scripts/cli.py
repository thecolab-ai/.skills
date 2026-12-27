#!/usr/bin/env python3
"""Read one page of ACCC acquisition notifications and waiver applications."""
import argparse
import html
import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

OWNER = "Australian Competition and Consumer Commission"
HOST = "www.accc.gov.au"
PATH = "/public-registers/acquisitions-and-mergers-registers/acquisitions-register"
ROOT = "https://" + HOST
SOURCE = ROOT + PATH
CASE = "field_acccgov_mcmsmergermatterno"
WARNING = "Assessment status alone does not establish approval. Open the case link for the determination."
CREDIT = "Based on ACCC data © Commonwealth of Australia"
SIZE = 20


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--title", help="ACCC title search, including word stems and separate words")
    group.add_argument("--case", help="exact case number, e.g. MN-35064")
    parser.add_argument("--page", type=int, default=1, help="page number starting at 1")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not 1 <= args.page <= 10000:
        raise InvalidInput("Page must be between 1 and 10000")
    params = {}
    if args.title is not None:
        title = args.title.strip()
        if not title.isprintable() or not 1 <= len(title) <= 128:
            raise InvalidInput("Specify 1–128 printable title characters")
        params["title"] = title
    if args.case is not None:
        if not re.fullmatch("(MN|WA)-[0-9]{5}", args.case.upper()):
            raise InvalidInput("Expected a case number such as MN-35064 or WA-55049")
        params[CASE] = args.case.upper()
    return params, args.page


def plain(value):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", value)).split())


def calendar_date(value):
    stamp, = re.findall(r'<time datetime="([0-9-]{10})T[^"]+"', value)
    parsed = date.fromisoformat(stamp)
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    if plain(value) != f"{parsed.day} {months[parsed.month-1]} {parsed.year}":
        raise ValueError("published and machine dates disagree")
    return stamp


def card(block, params):
    path, body = re.findall(r'<a href="([^"]+)">(.*?)</a>', block, re.S)[0]
    if not path.startswith(PATH + "/") or not re.fullmatch(r"[a-zA-Z0-9_%.-]+", path[len(PATH)+1:]):
        raise ValueError("invalid case link")
    title, = re.findall(r"<h3>(.*?)</h3>", body, re.S)
    title = plain(title)
    items = re.findall(r'<h3 class="field__label">(.*?)</h3>\s*<div class="field__item">(.*?)</div>', body, re.S)
    fields = {plain(k): v for k, v in items}
    if not title or len(fields) != len(items) or len(items) != body.count('class="field__label"'):
        raise ValueError("missing or duplicate register fields")
    case = plain(fields["Case number"])
    status = plain(fields["Acquisition status"])
    kind = plain(fields["Type"])
    date_key, prefix = {"Notification": ("Effective notification date", "MN"),
                        "Waiver": ("Waiver application date", "WA")}[kind]
    if not status or not re.fullmatch(prefix + "-[0-9]{5}", case):
        raise ValueError("missing status or invalid case number")
    if CASE in params and params[CASE] != case:
        raise ValueError("case filter mismatch")
    published = fields.get("Determination publication date")
    return dict(case_number=case, title=title, acquisition_status=status, case_type=kind,
                stage=plain(fields.get("Stage", "")) or None, date_label=date_key,
                date=calendar_date(fields[date_key]),
                determination_publication_date=calendar_date(published) if published is not None else None,
                case_url=ROOT + path)


def page_numbers(document, params, page):
    links = re.findall(r'<a class="page-link" href="\?([^"]+)" title="([^"]+)"', document)
    if not links:
        if page != 1 or 'class="page-link"' in document:
            raise ValueError("missing pagination")
        return 1
    numbers = {}
    for href, label in links:
        q = parse_qs(html.unescape(href))
        index, = q.pop("page")
        if q != {k: [v] for k, v in params.items()} or not index.isdigit():
            raise ValueError("unexpected page filters")
        number = int(index) + 1
        if numbers.setdefault(label, number) != number:
            raise ValueError("inconsistent page links")
    last = numbers.get("Go to last page", page)
    if (numbers.get("Current page") != page or last < page or last > 10000
            or numbers.get("Go to next page") != (page + 1 if page < last else None)):
        raise ValueError("inconsistent pager")
    return last


def read_page(params, page):
    values = dict(params)
    if page > 1:
        values["page"] = page - 1
    url = SOURCE + ("?" + urlencode(values) if values else "")
    source = nzfetch.fetch_text(url, allowed_hosts={HOST}, max_bytes=2_000_000, timeout=12, same_page=True)
    document = re.sub(r"<!--.*?-->", "", source, flags=re.S)
    heading, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", document, re.S)
    if plain(heading) != "Acquisitions register" or not re.search(r"<footer\b[^>]*>.*?</footer>", document, re.S):
        raise ValueError("incomplete register page")
    tree = empty_page.read(source)
    for key, value in params.items():
        echoes = tree.field(key)
        if (value, True) not in echoes or any(echo not in ("", value) for echo, _ in echoes):
            raise ValueError("search filter not applied")
    blocks = document.split('</h1>', 1)[1].split('<div class="views-row">')[1:]
    listing = document.split("</h1>", 1)[1].split("<footer", 1)[0]
    empty = re.findall(r'<div class="view-empty">\s*(?:<(?:p|strong)>)?\s*'
                       r'Couldn(?:\x27|&#039;|&apos;)t find any matches\.', listing)
    if empty:
        empty_page.check(source, region="main", notice="Couldn't find any matches.", fields=params)
        count = re.findall(r"\b([\d,]+) results?\b", plain(re.sub(r"<[^>]+>", " ", listing)))
        if (len(empty) != 1 or blocks or "accc-collapsed-card" in listing or "view-content" in listing
                or "page-link" in listing or any(int(n.replace(",", "")) for n in count)):
            raise ValueError("conflicting acquisition result count")
        if page != 1:
            raise InvalidInput("Page outside matching acquisition results")
        return url, [], 1, []
    last = page_numbers(document, params, page)
    empty_page.loaded(source)
    if page == last:
        # A corrupt header is isolated and reported per listing below.
        checked = re.sub(r'(<div class="views-row">.*?</a>)',
                         lambda m: m[0].replace("�", "&#xfffd;"), source, flags=re.S)
        empty_page.whole_list(checked, current=page)
    if (not 1 <= len(blocks) <= SIZE or (last > page and len(blocks) != SIZE)
            or len(blocks) != document.count('class="accc-collapsed-card__header"')):
        raise ValueError("incomplete register rows")
    rows, skipped = [], []
    for pos, block in enumerate(blocks, 1):
        try:
            if "\ufffd" in block.partition("</a>")[0]:
                raise ValueError("unreadable header")
            rows.append(card(block, params))
        except (ValueError, KeyError, IndexError):
            if CASE in params:
                raise
            skipped.append(f"Page {page} listing {pos}")
    if not rows:
        raise ValueError("no readable acquisition cards")
    if len({r["case_number"] for r in rows}) != len(rows):
        raise ValueError("duplicate acquisition")
    return url, rows, last, skipped


def lookup(params, page):
    url, rows, last, skipped = read_page(params, page)
    final_url, final_rows, final_skipped = url, rows, skipped
    if page < last:
        final_url, final_rows, checked, final_skipped = read_page(params, last)
        skipped.extend(final_skipped)
        if checked != last or {r["case_number"] for r in rows} & {r["case_number"] for r in final_rows}:
            raise ValueError("register changed during pagination")
    total = SIZE * (last - 1) + len(final_rows) + len(final_skipped)
    latest = max((max(row["date"], row["determination_publication_date"] or "") for row in rows), default=None)
    meta = provenance(url, OWNER, licence="CC BY 4.0 with exceptions", latest_data=latest)
    warning = WARNING
    if not rows:
        warning += " No acquisitions listed for this search. Check the ACCC for current status."
    if "title" in params:
        warning += " ACCC title searches can match word stems and separate words, including non-exact matches."
    meta.update(total=total, returned=len(rows), page=page, pages=last, last_page_url=final_url,
                partial=last > 1 or bool(skipped), skipped=skipped, skipped_count=len(skipped),
                next_page=page + 1 if page < last else None,
                paging_finished=page == last, warning=warning, attribution=CREDIT)
    return result_envelope(rows, meta)


def run(argv):
    def fail(code, message, exc=None):
        return error_envelope(code, message, provenance(SOURCE, OWNER),
                              retry_after=getattr(exc, "retry_after", None))

    try:
        return lookup(*query(argv))
    except InvalidInput as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc)
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        return fail(6, f"Cannot verify ACCC register page: {exc}")


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"{CREDIT} · page {meta['page']}/{meta['pages']} · {meta['returned']} of {meta['total']}")
        print(meta["warning"])
        if meta["skipped"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        for r in result["results"]:
            print(f"\n{r['case_number']} · {r['title']} · {r['case_type']}")
            print(f"{r['acquisition_status']} · stage {r['stage'] or 'unknown'}")
            print(f"{r['date_label']}: {r['date']} · determination publication: "
                  f"{r['determination_publication_date'] or 'unknown'}\n{r['case_url']}")
        print(f"Retrieved {meta['retrieved_at']} · {meta['source_url']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
