#!/usr/bin/env python3
"""Read a linked DAFF monthly imported food failure report from 2024 onwards."""
import unicodedata
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.agriculture.gov.au"
PATH = "/biosecurity-trade/import/goods/food/inspection-testing/failing-food-reports"
SOURCE = ROOT + PATH
OWNER = "Department of Agriculture, Fisheries and Forestry"
CREDIT = "© Department of Agriculture, Fisheries and Forestry. CC BY 4.0 unless otherwise stated. Filtered table rows."
NOTE = ("Monthly import inspection failures only, excluding label-only failures. "
        "Multiple test rows may describe the same food. No recall, clearance or current safety determination.")
HEADERS = ("date of fail", "product description", "country of origin", "producer name",
           "test applied / reason for fail", "results / units", "reference criteria", "food category")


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


def clean(cell):
    cell = re.sub(r"<br\s*/?>|</p>", " | ", cell)
    text = " ".join(html.unescape(re.sub(r"<[^>]*>", "", cell)).split())
    return text.strip(" |")


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.agriculture.gov.au"}, timeout=15, max_bytes=2000000,
                                         expect_json=False)
    if not isinstance(final, str) or final.split("#", 1)[0].removesuffix("/") != url:
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def fetch(url):
    page = fetch_text(url)
    if "</html>" not in page or re.search(r"""\brel\s*=\s*['"]?next\b|pager__item""", page, re.I):
        raise ValueError("Incomplete report page")
    return page


def heading(page):
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    return clean(title)


def updated(page, today):
    stamp, = re.findall(r'Page last updated:.{0,120}?<time datetime="([^"]+)"', page, re.S)
    day = datetime.fromisoformat(stamp).date()
    if day > today:
        raise ValueError("Future page update")
    return day


def choose(page, month, today):
    if heading(page).lower() != "failing food reports" or "\ufffd" in page:
        raise ValueError("Missing report directory")
    links = re.findall(r'<a href="(' + PATH + r'/[^"]+)"[^>]*>(.*?)</a>', page, re.S)
    reports = {}
    for path, label in links:
        # Older archive entries cannot invalidate a lookup in the recent directory.
        if len(reports) >= 12 and (month is None or month in reports):
            break
        key = datetime.strptime(clean(label), "%B %Y").strftime("%Y-%m")
        if key < "2024-01":
            break
        if not re.fullmatch(PATH + r"/[a-zA-Z0-9-]+", path) or key in reports:
            raise ValueError("Invalid or repeated report link")
        reports[key] = ROOT + path
    if len(reports) < 12 or list(reports) != sorted(reports, reverse=True):
        raise ValueError("Incomplete or reordered monthly directory")
    latest = next(iter(reports))
    if month and month not in reports:
        raise InputError(f"Month unavailable. Choose from {', '.join(reports)}")
    return month or latest, reports[month or latest]


def expand(page):
    table, = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (not rows or len(rows) != len(re.findall(r"<tr\b", table))
            or table.count("</tr>") != len(rows)):
        raise ValueError("Incomplete or changed report table")
    headers = tuple(clean(x).lower().replace("county of origin", "country of origin")
                    for x in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S))
    if headers != HEADERS:
        raise ValueError("Changed report headers")
    if len(rows) == 1:
        raise ValueError("Cannot verify a header-only monthly report")
    carry = {}
    for index, row in enumerate(rows[1:], 1):
        cells = re.findall(r"<td\b([^>]*)>(.*?)</td>", row, re.S)
        values = {i: value for i, (_, value) in carry.items()}
        carry = {i: (end, value) for i, (end, value) in carry.items() if end > index}
        if (len(cells) != len(re.findall(r"<td\b", row)) or len(cells) != row.count("</td>")
                or "colspan" in row or len(values) + len(cells) != 8
                or any("rowspan" in attrs and not re.search(r'rowspan="[1-9][0-9]*"', attrs)
                       for attrs, _ in cells)):
            # Never start a carry from a row whose column positions are uncertain.
            yield None
            continue
        for attrs, body in cells:
            col = next((i for i in range(8) if i not in values), None)
            values[col] = clean(body)
            if "rowspan" in attrs:
                span, = re.findall(r'rowspan="([0-9]+)"', attrs)
                end = index + int(span) - 1
                if end < index or end >= len(rows):
                    raise ValueError("Invalid or truncated row span")
                if end > index:
                    carry[col] = (end, values[col])
        yield [values[i] for i in range(8)]


def report(page, month, today, url, term):
    label = datetime.strptime(month, "%Y-%m").strftime("%B %Y")
    if not re.fullmatch(r"Failing Food Report\s*[-–—]\s*" + label, heading(page), re.I):
        raise ValueError("Report heading does not match selected month")
    changed = updated(page, today)
    rows, skipped = [], []
    for index, cells in enumerate(expand(page), 1):
        if cells is None:
            skipped.append(dict(row=index, product=None, published_date=None, reason="Unverified cell layout"))
            continue
        raw, product, origin, producer, reason, result, criteria, category = cells
        try:
            if any("\ufffd" in value for value in cells):
                raise ValueError("Unreadable text")
            day = datetime.strptime(raw, "%d/%m/%Y").date()
            failure_month = day.strftime("%Y-%m")
            if failure_month > month or day > changed:
                raise ValueError("Failure date after report month or update")
            if not product or not reason:
                raise ValueError("Missing product or failure reason")
            rows.append(dict(row=index, date_of_fail=day.isoformat(), prior_month=failure_month < month, product=product,
                             origin=origin or None, producer=producer or None, reason=reason,
                             result_units=result or None, criteria=criteria or None, category=category or None))
        except ValueError as exc:
            skipped.append(dict(row=index, product=product or None, published_date=raw, reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable report rows")
    text = plain(term)
    if re.fullmatch(r"[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}", term):
        try:
            iso = datetime.strptime(term, "%d/%m/%Y").date().isoformat()
        except ValueError as exc:
            raise InputError("Invalid failure date") from exc
        matches = [r for r in rows if r["date_of_fail"] == iso]
    elif order := re.fullmatch(r"(?:ho|holding order)\s*#?\s*([0-9]+)", text):
        pattern = rf"\bho (?:number |match |inc )*{order[1]}\b"
        matches = [r for r in rows if re.search(pattern, plain(r["category"]))]
    else:
        date_term = re.sub("[‐‑‒–—―−]", "-", term)
        matches = [r for r in rows if date_term in r["date_of_fail"] or any(
            text in plain(v) for k, v in r.items() if k != "date_of_fail" and isinstance(v, str))]
    meta = provenance(url, OWNER, licence=CREDIT, latest_data=month)
    meta.update(total=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                partial=bool(skipped), skipped=skipped, skipped_count=len(skipped), warning=NOTE,
                report_updated=changed.isoformat())
    earlier = [r["row"] for r in matches if r["prior_month"]]
    if earlier:
        meta["warning"] += f" Earlier failure dates printed in this report on rows {earlier}."
    if not matches and skipped:
        return error_envelope(6, "No verified match in partial report", meta)
    elif not matches:
        return error_envelope(2, "No verified matching test row in the selected report", meta)
    return result_envelope(matches, meta)


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="Linked YYYY-MM from 2024 onwards (default newest)")
    parser.add_argument("--search", help="case-insensitive substring in a published field")
    parser.add_argument("--json", action="store_true")
    url = SOURCE
    try:
        args = parser.parse_args(argv)
        if args.month is not None:
            args.month = re.sub("[‐‑‒–—―−]", "-", args.month.strip())
            if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
                raise InputError("Supply YYYY-MM")
        term = (args.search or "").strip()
        if args.search is not None and not plain(term):
            raise InputError("Supply non-blank search text")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        directory = fetch(url)
        index_date = updated(directory, today)
        month, url = choose(directory, args.month, today)
        if month > index_date.strftime("%Y-%m"):
            raise ValueError("Report month beyond directory update")
        data = report(fetch(url), month, today, url, term)
        if not args.month and (today - datetime.strptime(month, "%Y-%m").date()).days > 125:
            data["meta"]["warning"] += " Latest report month began over 125 days ago."
        return data
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify DAFF report: {exc}", provenance(url, OWNER))


def main(argv):
    data = query(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        if meta.get("partial"):
            print("Partial results | skipped", meta["skipped_count"], meta["skipped"], file=sys.stderr)
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print("DAFF {latest_data} | {returned} of {total} test rows | updated {report_updated}".format(**meta))
            print(meta["warning"])
            for row in data["results"]:
                print(*("unknown" if value is None else value for key, value in row.items()
                        if key != "prior_month"), sep=" | ")
            print(meta["source_url"], "retrieved", meta["retrieved_at"], CREDIT)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
