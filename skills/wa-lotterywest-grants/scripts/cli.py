#!/usr/bin/env python3
"""Find community grants in Lotterywest's published table."""
import html
import argparse
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlencode

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.lotterywest.wa.gov.au"
URL = "https://www.lotterywest.wa.gov.au/grants/grant-recipients"
API = "https://www.lotterywest.wa.gov.au/api/grants/approved"
LICENCE = "© Lotterywest. All rights reserved."
AWST = timezone(timedelta(hours=8))
SIZE = 500
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
NOTICE = ("For general community information only. Unsuitable for official reporting. "
          "The site describes the last year but coverage and update timing are unconfirmed. "
          "Dates and amounts are listed approvals. Payment dates unknown.")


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


def verify(ok):
    if not ok:
        raise ValueError("Unexpected grant data")


def fetch():
    rows = []
    total, pages, page = None, 1, 1
    while page <= pages:
        params = dict(limit=SIZE, maxPage=page, page=page, pageSize=SIZE, slug="grant-recipients")
        data = empty_page.no_error(nzfetch.fetch_json(API + "?" + urlencode(params), allowed_hosts={HOST},
                                  timeout=15, max_bytes=1_500_000, same_page=True))
        if page == 1:
            total = data["totalCount"]
            verify(type(total) is int and 0 <= total <= SIZE * 10)
            pages = (total + SIZE - 1) // SIZE
        verify(all(type(data[key]) is int for key in ("totalCount", "totalPages", "pageSize", "page")))
        verify(data["totalCount"] == total and data["totalPages"] == pages and data["pageSize"] == SIZE
               and data["page"] == page and data["hasNextPage"] is (page < pages)
               and data["hasPreviousPage"] is (page > 1))
        batch = data["data"]
        verify(isinstance(batch, list) and len(batch) == min(SIZE, total - len(rows)))
        if page > 1:
            verify(all(batch != rows[i:i + len(batch)] for i in range(0, len(rows), SIZE))
                   and rows[-1] != batch[0])
        rows.extend(batch)
        page += 1
    return rows, pages


def text(s):
    verify(isinstance(s, str) and s.strip() and "\ufffd" not in s)
    return " ".join(s.split())


def grant(row, today):
    verify(row["publication choice"] == "Published" and row["state"] in ("Granted", "Acquitted"))
    day, month, year = row["date"].split("-")
    stamp = date(int(year), MONTHS.index(month) + 1, int(day))
    verify(2000 <= stamp.year and stamp <= today)
    amount = row["amount"]
    verify(re.fullmatch(r"\$(?:0|[1-9]\d{0,2}(?:,\d{3})*)(?:\.\d{2})?", amount))
    return dict(date=stamp.isoformat(), organisation=text(row["organisation"]),
                purpose=text(row["purpose"]), amount_aud=amount, location=text(row["location"]))


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="substring in organisation or purpose")
    parser.add_argument("--region", help="exact region within a listed location")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Lotterywest", licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        for value in (args.search, args.region):
            if value is not None and not any(c.isalnum() for c in value):
                raise Invalid("Supply a nonblank keyword or region")
        term = plain(args.search or "")
        region = plain(args.region or "")
        records, pages = fetch()
        today = today or datetime.now(AWST).date()
        valid, skipped = [], []
        for n, row in enumerate(records, 1):
            try:
                valid.append(grant(row, today))
            except (TypeError, KeyError, ValueError, AttributeError, OverflowError):
                skipped.append(n)
        verify(valid or not records)
        dates = [r["date"] for r in valid]
        regions = sorted({part.strip() for r in valid for part in r["location"].split(",")})
        if valid and not skipped and region and region not in {plain(r) for r in regions}:
            raise Invalid("No verified region with this name. Readable labels include " + ", ".join(regions))
        selected = [r for r in valid if (not region or region in [plain(p) for p in r["location"].split(",")])
                    and (term in plain(r["organisation"]) or term in plain(r["purpose"]))]
        latest = max(dates, default=None)
        notice = NOTICE
        if not dates:
            notice += " No grants listed. Current funding and eligibility are unknown."
        elif (today - date.fromisoformat(latest)).days > 60:
            notice += " Possibly stale. Newest readable approval is over 60 days old."
        meta = provenance(URL, "Lotterywest", licence=LICENCE, latest_data=latest)
        meta.update(earliest_data=min(dates, default=None), timezone="Australia/Perth", currency="AUD",
                    total=len(records), returned=len(selected), pages=pages, paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped_rows=skipped, notice=notice)
        if records and not selected:
            if skipped:
                return error_envelope(6, "No match in the readable grants. Some rows could not be read.", meta)
            raise Invalid("No matching grant in the published table. Grants outside this table are unknown.")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (TypeError, KeyError, ValueError, IndexError):
        return error_envelope(6, "Cannot verify published grants, dates or complete pages", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        print("Lotterywest", URL, "retrieved", m["retrieved_at"])
        print("{returned} of {total} rows. All {pages} pages read.".format(**m))
        if m["total"]:
            print("Readable dates {earliest_data} to {latest_data} (WA, AWST).".format(**m))
        print(m["notice"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], "rows with unknown matches", *m["skipped_rows"])
        for r in data["results"]:
            print("\n{date} | {organisation} | AUD {amount_aud} | {location}\n{purpose}".format(**r))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
