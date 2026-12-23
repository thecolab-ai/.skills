#!/usr/bin/env python3
"""Read Gisborne District Council facility closure notices."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

URL = "https://www.gdc.govt.nz/recreation/facility-closures"
OWNER = "Gisborne District Council"
TERMS = "© Gisborne District Council. Non-commercial use, subject to council terms."
HEADINGS = ["Facility / Park Name", "Field #", "Status", "Updated", "Review Date", "Notes"]
NOTE = ("Current access unknown. Notices may be stale. Review dates do not confirm reopening. "
        "Unlisted facilities have unknown status.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(cell):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", cell)).split())


def fold(name):
    return unicodedata.normalize("NFD", name.casefold()).replace("\u0304", "").replace("’", "'")


def timestamp(value):
    # Keep the council's local wall clock. The table gives no UTC offset.
    return datetime.strptime(value, "%d %b %Y %I:%M%p").isoformat(timespec="minutes")


def parse(page, now):
    if ("<h1>Facility closures</h1>" not in page or "</html>" not in page or "\ufffd" in page
            or page.count("<table") != 1 or re.search(r"""rel=['"]next['"]|class="[^"]*pagin""", page, re.I)):
        raise ValueError("Unexpected or incomplete facility closures page")
    table = re.search(r"<table\b[^>]*>\s*<thead>(.*?)</thead>\s*<tbody>(.*?)</tbody>\s*</table>", page, re.S)
    if not table or [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", table[1], re.S)] != HEADINGS:
        raise ValueError("Missing or changed facility closure headings")
    body = table[2]
    pattern = r"<tr\b[^>]*>(.*?)</tr>"
    if re.sub(pattern, "", body, flags=re.S).strip():
        raise ValueError("Incomplete facility closure table")
    notices = []
    for row in re.findall(pattern, body, re.S):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        if len(cells) != 6 or row.count("<td") != 6:
            raise ValueError("Incomplete facility closure row")
        name, field, state, updated, review, notes = map(clean, cells)
        stamp = timestamp(updated)
        if not name or not state or stamp > now:
            raise ValueError("Missing facility or status, or future update")
        review_at = timestamp(review) if review else None
        notice = dict(facility=name, field=field or None, published_status=state,
                      updated=stamp, review=review_at, notes=notes or None,
                      review_due_or_past=review_at <= now if review_at else None)
        if notice in notices:
            raise ValueError("Repeated closure row")
        notices.append(notice)
    if not notices:
        raise ValueError("No facility closure rows published. Current access unknown.")
    return notices


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--facility", help="part of a facility or park name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = fold(args.facility.strip()) if args.facility is not None else ""
        if args.facility is not None and not term:
            raise InputError("Supply a nonblank facility name")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.gdc.govt.nz"}, timeout=15, max_bytes=1_000_000)
        now = datetime.now(NZ).replace(tzinfo=None).isoformat(timespec="minutes")
        notices = parse(page, now)
        found = [n for n in notices if term in fold(n["facility"])]
        if not found:
            raise InputError("No matching council notice. Current access unknown.")
        meta = provenance(URL, OWNER, licence=TERMS, latest_data=max(n["updated"] for n in notices))
        meta.update(total=len(notices), matched=len(found), paging_complete=True,
                    latest_data_kind="newest update across the table", timezone="Pacific/Auckland", note=NOTE)
        return result_envelope(found, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify facility notices: {exc}", provenance(URL, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(TERMS)
        print(f"{meta['matched']} of {meta['total']} notices · Pacific/Auckland · latest table update {meta['latest_data']}")
        print(NOTE)
        for row in data["results"]:
            field = f" · field {row['field']}" if row["field"] else ""
            due = " (due or past)" if row["review_due_or_past"] else ""
            print(f"{row['facility']}{field} · {row['published_status']} · {row['notes'] or 'no notes'}")
            print(f"  Updated {row['updated']} · review {row['review'] or 'unknown'}{due}")
        print(f"{URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
