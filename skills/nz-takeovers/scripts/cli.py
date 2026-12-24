#!/usr/bin/env python3
"""Find entries in the New Zealand Takeovers Panel Transactions Register."""
import html
import unicodedata
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.takeovers.govt.nz"
REGISTER = ROOT + "/transactions/transactions-register"
URL = REGISTER + "/fetch"
NOTICE = ("The Panel reports gaps in historical coverage and documents. Dates are as listed "
          "and can represent different events. Transaction outcomes are not supplied by this index.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def record(item):
    if not isinstance(item, dict) or type(item.get("ID")) is not int:
        raise ValueError("Missing transaction ID")
    for field in ("Title", "TransactionType", "Link", "Exemptions"):
        if not isinstance(item.get(field), str) or not item[field].strip():
            raise ValueError(f"Missing {field}")
    if not re.fullmatch(r"/transactions/transactions-register/[\w-]+", item["Link"]):
        raise ValueError("Unexpected transaction link")
    if item["Exemptions"] not in ("Yes", "No"):
        raise ValueError("Unrecognised exemption flag")
    other = item.get("OtherCompany") or ""
    if not isinstance(other, str):
        raise ValueError("Unexpected other party format")
    listed = item.get("Date") or None
    if listed:
        if not isinstance(listed, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", listed):
            raise ValueError("Unexpected transaction date")
        date.fromisoformat(listed)
    return dict(id=item["ID"], company=item["Title"].strip(), other_party=other.strip() or None,
                date=listed, transaction_type=item["TransactionType"].strip(),
                exemptions=item["Exemptions"], url=ROOT + item["Link"])


def parse(data):
    # The Panel's app loads one JSON object. Refuse newly paginated responses.
    if not isinstance(data, dict) or set(data) != {"Transactions", "TransactionTypes", "Exemptions"}:
        raise ValueError("Changed or paginated register response")
    if not all(isinstance(v, list) for v in data.values()) or not data["TransactionTypes"] or not data["Exemptions"]:
        raise ValueError("Empty or invalid register")
    options = data["TransactionTypes"]
    if not all(isinstance(t, dict) and isinstance(t.get("ID"), str) and t["ID"] for t in options):
        raise ValueError("Missing transaction type options")
    rows, skipped = [], []
    for number, item in enumerate(data["Transactions"], 1):
        try:
            rows.append(record(item))
        except ValueError as exc:
            skipped.append(dict(row=number, id=item.get("ID") if isinstance(item, dict) else None,
                                reason=str(exc)))
    if data["Transactions"] and (not any(row["date"] for row in rows) or not any(row["other_party"] for row in rows)):
        raise ValueError("Missing readable records, dates or other parties")
    types = {t["ID"].casefold() for t in options}
    types.update(row["transaction_type"].casefold() for row in rows)
    return rows, skipped, types


def type_names(label):
    full = plain(label)
    category, _, subtype = full.partition(" (")
    return full, category, subtype.removesuffix(")")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--query", help="company or other party substring")
    parser.add_argument("--year", help="four-digit year of the register date")
    parser.add_argument("--type", help="register category, subtype or full transaction type")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Takeovers Panel", licence="Crown copyright, CC BY 4.0 unless otherwise indicated")
    try:
        args = parser.parse_args(argv)
        if any(value is not None and not plain(value) for value in (args.query, args.type)):
            raise InputError("Supply non-empty filters")
        if args.year is not None and not re.fullmatch("[1-9][0-9]{3}", args.year):
            raise InputError("Expected YYYY")
        payload = nzfetch.fetch_json(URL, timeout=10, allowed_hosts={"www.takeovers.govt.nz"}, max_bytes=2_000_000, same_page=True)
        rows, skipped, types = parse(payload)
        meta.update(provenance(URL, "Takeovers Panel", latest_data=max((r["date"] for r in rows if r["date"]), default=None)))
        meta.update(register_url=REGISTER, notice=NOTICE, total=len(payload["Transactions"]),
                    paging_complete=True, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if args.type:
            kind = plain(args.type)
            if kind not in {plain(t) for t in types}:
                raise InputError("Unknown transaction type. Choose from " + ", ".join(sorted(types)))
            rows = [r for r in rows if kind in type_names(r["transaction_type"])]
        if args.query:
            query = plain(args.query)
            rows = [r for r in rows if query in plain(r["company"])
                    or query in plain((r["other_party"] or ""))]
        if args.year:
            meta["undated_excluded"] = [r["url"] for r in rows if not r["date"]]
            rows = [r for r in rows if (r["date"] or "")[:4] == args.year]
        meta["matched"] = len(rows)
        if not payload["Transactions"]:
            meta["notice"] += " No transactions listed. Current transaction status is unknown."
        elif not rows and skipped:
            raise ValueError(f"No match, but {len(skipped)} register rows could not be read")
        elif not rows:
            raise InputError("No matching entry among the readable register rows for these filters")
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    data = run(argv)
    code = data.get("error", {}).get("code", 0)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
        return code
    out = sys.stderr if code else sys.stdout
    if code:
        print(data["error"]["message"], file=out)
    meta = data["meta"]
    print(f"Takeovers Panel | {meta['source_url']} | retrieved {meta['retrieved_at']}", file=out)
    if "total" in meta:
        print(f"Register rows {meta['total']} | latest listed date {meta.get('latest_data', 'unknown')} | single response", file=out)
        print(meta["notice"], file=out)
        for item in meta["skipped"]:
            print(f"Partial result, skipped row {item['row']} ID {item['id']} | {item['reason']}", file=out)
        for url in meta.get("undated_excluded", []):
            print("Excluded from year search, date unknown", url, file=out)
    if not code:
        print(f"{meta['matched']} matches")
        for r in data["results"]:
            print(" | ".join([r["date"] or "Undated", r["company"], r["other_party"] or "Other party unknown",
                              r["transaction_type"], "Exemptions " + r["exemptions"], r["url"]]))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
