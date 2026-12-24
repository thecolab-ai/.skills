#!/usr/bin/env python3
"""Read one of DPMC's monthly OIA response tables."""
import argparse
import unicodedata
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

ROOT = "https://www.dpmc.govt.nz"
INDEX = ROOT + "/publications"
PUBLISHER = "Department of the Prime Minister and Cabinet"
LICENCE = "Crown copyright, CC BY 4.0 unless otherwise stated"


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


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def elements(tag, fragment):
    parts = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", fragment, re.I | re.S)
    if len(parts) != len(re.findall(rf"<{tag}\b", fragment, re.I)):
        raise ValueError(f"Incomplete {tag} in DPMC page")
    return parts


def page_date(page, field):
    # The visible calendar date can differ from a NZ conversion of the CMS timestamp.
    part = page.partition("resource__field-" + field)[2][:600]
    times = re.findall(r"<time\b[^>]*>(.*?)</time>", part, re.S)
    if not times:
        raise ValueError(f"Missing DPMC {field}")
    return datetime.strptime(clean(times[0]), "%A, %d %B %Y").date()


def read_row(cells, month):
    if len(cells) != 3 or not clean(cells[1]):
        raise ValueError("missing column or reference")
    sent, reference, title = map(clean, cells)
    for fmt in ("%d %b %Y", "%d %B %Y"):
        try:
            date = datetime.strptime(sent, fmt)
            break
        except ValueError:
            continue
    else:
        raise ValueError("unrecognised sent date")
    if date.strftime("%Y-%m") != month or date.date() > datetime.now(NZ).date():
        raise ValueError("sent date outside the requested month or in the future")
    links = re.findall(r'<a\b[^>]*?\shref=["\']([^"\']+)["\'][^>]*>(.*?)</a>', cells[2], re.I | re.S)
    if not links or len(links) != len(elements("a", cells[2])) or not title:
        raise ValueError("missing title or file link")
    files = []
    for path, label in links:
        url = urljoin(ROOT, html.unescape(path))
        if not url.startswith(ROOT + "/sites/default/files/") or not clean(label):
            raise ValueError("unexpected file link")
        files.append({"label": clean(label), "url": url})
    # Preserve the full published labels on each link, even when two files share a title.
    if clean(re.sub(r"<a\b[^>]*>.*?</a>", "", cells[2], flags=re.S | re.I)) == "":
        titles = [re.sub(r"\s*\[[A-Z0-9]+, [^]]+\]$", "", f["label"]) for f in files]
        title = " / ".join(dict.fromkeys(titles))
    return {"date_sent": date.date().isoformat(), "reference": reference,
            "title": title, "files": files}


def parse(page, period, query):
    month = period.strftime("%Y-%m")
    expected = "Responses to Official Information Act Requests - " + period.strftime("%B %Y")
    if [clean(h).casefold() for h in elements("h1", page)] != [expected.casefold()]:
        raise ValueError(f"Expected DPMC responses for {month}")
    if "</main>" not in page or "pager__item--next" in page or 'rel="next"' in page:
        raise ValueError("Incomplete or paginated DPMC page")
    empty_page.no_next_page(page)
    issued = page_date(page, "issue-date")
    updated = page_date(page, "last-updated")
    if not period.date() <= issued <= updated <= datetime.now(NZ).date():
        raise ValueError("Inconsistent DPMC page dates")
    tables = elements("table", page)
    if len(tables) != 1:
        raise ValueError("Expected one monthly response table")
    rows = elements("tr", tables[0])
    if not rows or [clean(h).casefold() for h in elements("th", rows[0])] != [
        "date sent", "oia reference", "title"
    ]:
        raise ValueError("Unexpected DPMC response columns")
    if len(rows) == 1:
        main_part, = elements("main", page)
        empty_page.check(page, region=main_part)
    results, skipped = [], []
    for number, row in enumerate(rows[1:], 1):
        cells = elements("td", row)
        try:
            record = read_row(cells, month)
        except ValueError as exc:
            skipped.append({"row": number, "reference": clean(cells[1]) if len(cells) > 1 else None,
                            "reason": str(exc)})
            continue
        if query.casefold() in record["reference"].casefold() or plain(query) in plain(record["title"]):
            results.append(record)
    if len(rows) > 1 and len(rows) - 1 == len(skipped):
        raise ValueError("No readable DPMC response rows")
    return results, dict(month=month, issue_date=issued.isoformat(), latest_data=updated.isoformat(),
                         total_rows=len(rows) - 1, matches=len(results), skipped_count=len(skipped),
                         skipped=skipped, partial=bool(skipped), paging_complete=True)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    releases = sub.add_parser("month", help="look up published responses for one month")
    releases.add_argument("period", metavar="YYYY-MM")
    releases.add_argument("--query", help="substring of title or OIA reference")
    releases.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"[1-9][0-9]{3}-(0[1-9]|1[0-2])", args.period):
            raise InputError("Expected YYYY-MM")
        period = datetime.strptime(args.period, "%Y-%m")
        if period.date() > datetime.now(NZ).date():
            raise InputError("Future month")
        if args.query is not None and not plain(args.query):
            raise InputError("Blank query")
        url += "/responses-official-information-act-requests-" + period.strftime("%B-%Y").lower()
        page = nzfetch.fetch_text(url, timeout=10, max_bytes=2_000_000, allowed_hosts={"www.dpmc.govt.nz"}, same_page=True)
        results, details = parse(page, period, (args.query or "").strip())
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        else:
            code = 6
        message = str(exc) if code == 2 else f"Cannot verify monthly list at {url}: {exc}"
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, PUBLISHER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code

    meta = {**provenance(url, PUBLISHER, licence=LICENCE), **details}
    if not details["total_rows"]:
        meta["note"] = "No responses listed for this month. Other releases are unknown."
    elif not results:
        code = 6 if meta["partial"] else 2
        message = f"No matching title or reference in the readable rows for {args.period}"
        if meta["partial"]:
            message += ", and some rows could not be read"
        if args.json:
            print(json.dumps(error_envelope(code, message, meta), ensure_ascii=False))
        else:
            print(f"{message} | {url} | retrieved {meta['retrieved_at']}", file=sys.stderr)
            for item in meta["skipped"]:
                print(f"Partial result, skipped row {item['row']} {item['reference']} — {item['reason']}",
                      file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(result_envelope(results, meta), ensure_ascii=False))
    else:
        print(f"DPMC {meta['month']} | issued {meta['issue_date']} | updated {meta['latest_data']}")
        print(f"{url} | retrieved {meta['retrieved_at']}")
        print(f"{len(results)} matches from {meta['total_rows']} listed rows | single page")
        if "note" in meta:
            print(meta["note"])
        if meta["partial"]:
            print(f"Partial result, skipped {meta['skipped_count']} rows")
            for item in meta["skipped"]:
                print(f"  Row {item['row']} {item['reference']} — {item['reason']}")
        for row in results:
            print(row["date_sent"], row["reference"], row["title"])
            for file in row["files"]:
                print(" ", file["label"], file["url"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
