#!/usr/bin/env python3
"""Read seven days of Australian NLRS saleyard yardings from MLA report 4."""
import unicodedata
import html
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "api-mlastatistics.mla.com.au"
REPORT = "https://" + HOST + "/report/4"
DIRECTORY = "https://" + HOST + "/saleyard"
OWNER = "Meat & Livestock Australia Limited"
CREDIT = "Reproduced courtesy of Meat & Livestock Australia Limited – www.mla.com.au"
TERMS = "MLA Market Report and Information Terms of Use"
AEST = timezone(timedelta(hours=10))
NOTE = ("Reported yardings in head. Missing rows do not imply zero. No confirmation of sales. "
        "Daily data updated at midnight AEST (UTC+10). Sheep and lamb are separate categories.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    data = nzfetch.fetch_json(url, allowed_hosts=[HOST], timeout=20, max_bytes=200_000, same_page=True)
    if not isinstance(data, dict) or data.get("message") != "Data returned":
        raise ValueError("Unrecognised MLA response")
    total, rows, notice = data.get("total number rows"), data.get("data"), data.get("Disclaimer")
    if data.get("error") or data.get("errors"):
        raise ValueError("MLA reported an error")
    if (type(total) is not int or total < 0 or not isinstance(rows, list) or
            not isinstance(notice, str) or not notice.strip()):
        raise ValueError("Unverified count, data or terms")
    return total, rows, notice


def directory():
    total, rows, notice = fetch(DIRECTORY)
    if len(rows) != total:
        raise ValueError("Incomplete saleyard directory")
    labels, counts, skipped = {}, Counter(), []
    for pos, row in enumerate(rows, 1):
        try:
            code = row["saleyard_id"]
            if not isinstance(code, str) or not re.fullmatch(r"[A-Z]{3}", code):
                raise ValueError
            counts[code] += 1
            name, state = row["saleyard_desc"], row["state_id"]
            if not isinstance(name, str) or not name.strip() or "\ufffd" in name or not re.fullmatch("[A-Z]{2,3}", state):
                raise ValueError
            labels[code] = (name.strip(), state)
        except (TypeError, KeyError, ValueError):
            skipped.append(f"Directory row {pos}")
    for code, count in counts.items():
        if count > 1:
            labels.pop(code, None)
            skipped.append("Ambiguous directory code " + code)
    if rows and not labels:
        raise ValueError("No verifiable saleyards")
    return labels, skipped, notice


def report(category, start, end):
    rows, urls = [], []
    params = dict(fromDate=start.isoformat(), toDate=end.isoformat(), category=category)
    for page in range(1, 6):
        url = REPORT + "?" + urlencode(dict(params, page=page))
        total, items, notice = fetch(url)
        urls.append(url)
        if page == 1:
            expected, terms = total, notice
        if total != expected or notice != terms or len(items) != min(100, total-len(rows)):
            raise ValueError("Changed or incomplete MLA report page")
        rows.extend(items)
        if len(rows) == total:
            return rows, urls, terms
    raise ValueError("Seven-day report exceeds page limit")


def verified(rows, category, start, end, labels):
    candidates, skipped, counts = [], [], Counter()
    for pos, row in enumerate(rows, 1):
        try:
            day = date.fromisoformat(row["result_date"])
            code, sale, count = row["saleyard_id"], row["tranx_type_id"], row["head_count"]
            name, state = labels[code]
            if (not start <= day <= end or day.isoformat() != row["result_date"] or
                    row["category_desc"] != category or row["state_id"] != state or
                    not isinstance(sale, str) or not sale.strip() or "\ufffd" in sale):
                raise ValueError
            key = (day, code, sale.strip().casefold())
            counts[key] += 1
            if (type(count) not in (int, float) or not math.isfinite(count) or
                    count != int(count) or count < 0):
                raise ValueError
            record = dict(date=day.isoformat(), category=category, saleyard_id=code, saleyard=name,
                          state=state, sale_type=sale.strip(), head_count=int(count))
            candidates.append((pos, key, record))
        except (KeyError, TypeError, ValueError, OverflowError):
            skipped.append(f"Report row {pos} (unverified)")
    results = []
    for pos, key, row in candidates:
        if counts[key] > 1:
            skipped.append(f"Report row {pos} (duplicate date, saleyard and sale type)")
        else:
            results.append(row)
    results.sort(key=lambda r: (r["date"], r["saleyard_id"], r["sale_type"]))
    return results, skipped


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("category", choices=("Cattle", "Sheep", "Lamb"), type=str.title)
    parser.add_argument("--end", help="Last day of the seven-day period YYYY-MM-DD, default yesterday AEST")
    parser.add_argument("--saleyard", help="Exact saleyard name or code")
    parser.add_argument("--json", action="store_true")
    meta = provenance(REPORT, OWNER, licence=TERMS)
    meta.update(credit=CREDIT, note=NOTE, directory_url=DIRECTORY)
    try:
        args = parser.parse_args(argv)
        term = (args.saleyard or "").strip().casefold()
        if args.saleyard is not None and not plain(term):
            raise Invalid("Supply a saleyard name or code")
        today = today or datetime.now(AEST).date()
        try:
            end = date.fromisoformat(args.end) if args.end is not None else today-timedelta(days=1)
            start = end-timedelta(days=6)
        except (ValueError, OverflowError):
            raise Invalid("Use YYYY-MM-DD") from None
        if end >= today or (args.end is not None and args.end != end.isoformat()):
            raise Invalid("Use YYYY-MM-DD before today AEST")
        labels, problems, notice = directory()
        yards = []
        if term:
            yards = [code for code, (name, _) in labels.items()
                     if term == code.casefold() or plain(term) == plain(name)]
            # An empty directory cannot name the yard. The report decides whether anything is listed.
            if not yards and (labels or problems):
                if problems:
                    raise ValueError("No verified match in incomplete saleyard directory")
                raise Invalid("Use one exact published saleyard name or code")
        raw, urls, terms = report(args.category, start, end)
        rows, skipped = verified(raw, args.category, start, end, labels)
        results = [r for r in rows if not yards or r["saleyard_id"] in yards]
        partial = bool(skipped or problems)
        meta.update(source_url=urls[0], report_urls=urls, pages=len(urls), paging_complete=True,
                    disclaimer=terms, directory_disclaimer=notice, category=args.category,
                    start=start.isoformat(), end=end.isoformat(), total=len(raw), returned=len(results),
                    skipped_count=len(skipped), skipped=skipped, directory_issues=problems, partial=partial)
        if not raw:
            if problems:
                raise ValueError("No yardings listed, but the saleyard directory is only partly readable")
            meta["note"] = "No yardings listed for the requested period. Actual yardings are unknown. " + NOTE
            return result_envelope([], meta)
        if not results:
            return error_envelope(6 if partial else 2, "No verified matching yardings. " + NOTE, meta)
        latest = date.fromisoformat(results[-1]["date"])
        meta.update(latest_data=latest.isoformat(), older_than_seven_days=(today-latest).days > 7)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify MLA yardings: {exc}", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], m.get("skipped", ""), file=sys.stderr)
    else:
        print(CREDIT, NOTE, sep="\n")
        print(m["category"], m["start"], "to", m["end"])
        if m["returned"]:
            print("Latest match", m["latest_data"], "OVER SEVEN DAYS OLD" if m["older_than_seven_days"] else "")
        if "note" in m:
            print(m["note"])
        print(m["returned"], "matches in", m["total"], "source rows across", m["pages"], "page(s)")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"], m["directory_issues"])
        for r in doc["results"]:
            print(r["date"], r["state"], r["saleyard_id"], r["saleyard"], r["sale_type"], r["head_count"], "head")
        print("Retrieved", m["retrieved_at"], DIRECTORY, *m["report_urls"])
        print(*dict.fromkeys([m["disclaimer"], m["directory_disclaimer"]]), sep="\n")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
