#!/usr/bin/env python3
"""Read one page of Pharmac's New Zealand consultation and decision index."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.pharmac.govt.nz"
BASE = "https://" + HOST
INDEX = BASE + "/api/consultationdecisionindex/data/7924"
TYPES = {x.lower(): x for x in ("Consultation", "Tender", "Decision", "RFP")}
SUBJECTS = {"hospital devices": (1, "Hospital devices"), "medicines": (2, "Medicines"), "covid 19": (4, "COVID-19")}
SIZE = 25
NOTE = ("Extracted and reformatted from pharmac.govt.nz, owned by Pharmac. Pharmac does not endorse this use. "
        "Index labels only. Check each notice for corrections, current status and full closing date "
        "and time. A closing label may omit the year. Dates are NZ calendar dates.")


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


def string(value, optional=False):
    if not isinstance(value, str) or "\ufffd" in value or (not value.strip() and not optional):
        raise ValueError("Invalid notice text")
    return value.strip() or None


def day(value):
    return datetime.strptime(string(value), "%d %B %Y").date().isoformat()


def check_filters(item, kind, subject):
    # Check readable filters even if a different field later disqualifies this item.
    if not isinstance(item, dict):
        return
    if kind and item.get("Type") in TYPES.values() and item["Type"] != kind:
        raise ValueError("Index did not honour the requested type")
    subjects = item.get("Subjects")
    if subject and isinstance(subjects, list):
        try:
            labels = [string(s["Title"]) for s in subjects]
        except (ValueError, KeyError, TypeError):
            return  # notice() will reject this malformed item
        if subject not in labels:
            raise ValueError("Index did not honour the requested subject")


def notice(item):
    path = string(item["Link"])
    if (not re.fullmatch(r"/news-and-resources/consultations-and-decisions/[\w%-]+/?", path)
            or item["Type"] not in TYPES.values() or not isinstance(item["Subjects"], list)
            or type(item["ID"]) is not int):
        raise ValueError("Unexpected link, type, subject list or ID")
    try:
        abstract = string(item.get("Abstract"), optional=True)
    except ValueError:
        abstract = None
    return dict(id=item["ID"], title=string(item["Title"]), type=item["Type"],
                published=day(item["PublishDate"]), updated=day(item["LastUpdatedDate"]),
                closing_label=string(item["ClosesOnDateTime"], optional=True),
                abstract=abstract,
                subjects=[string(s["Title"]) for s in item["Subjects"]], url=BASE + path)


def parse(payload, page, kind, subject=None):
    data = payload["Data"]
    total, pages, items = data["Total"], data["Pages"], data["Items"]
    if (type(total) is not int or total < 0 or type(pages) is not int
            or pages != max(1, (total + SIZE - 1) // SIZE) or not isinstance(items, list)):
        raise ValueError("Unexpected pagination")
    if total == 0 and (set(payload) != {"Data"} or set(data) != {"Total", "Pages", "Items"}):
        raise ValueError("Unexpected empty notice response")
    if page > pages:
        raise InputError(f"Only {pages} pages listed")
    if len(items) != min(SIZE, total - SIZE * (page - 1)):
        raise ValueError("Missing or incomplete notice page")
    rows, skipped = [], []
    ids, links = set(), set()
    for number, item in enumerate(items, 1):
        check_filters(item, kind, subject)
        try:
            row = notice(item)
            if row["id"] in ids or row["url"] in links:
                raise ValueError("Repeated notice")
        except (ValueError, KeyError, TypeError):
            fields = item if isinstance(item, dict) else {}
            title = fields.get("Title")
            label = title.strip()[:120] if isinstance(title, str) else ""
            skipped.append(f"item {number} (ID {fields.get('ID', '?')}) {label}".rstrip())
            continue
        ids.add(row["id"])
        links.add(row["url"])
        rows.append(row)
    return rows, total, pages, skipped


def verify_url(url, final):
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc != HOST
            or actual.path.removesuffix("/") != requested.path
            or sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(requested.query, keep_blank_values=True))):
        raise ValueError("Unexpected redirect or changed search parameters")


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--type", type=str.lower, choices=TYPES)
    parser.add_argument("--subject", type=plain, choices=SUBJECTS, help="Medicines, Hospital devices or COVID-19")
    parser.add_argument("--keyword", help="Pharmac site search, including notice text")
    parser.add_argument("--fold-keyword", action="store_true", help="Simplify accents, case and punctuation before searching")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = INDEX

    def meta():
        return provenance(url, "Pharmac", licence="CC BY 4.0 unless otherwise stated")

    try:
        args = parser.parse_args(argv)
        if args.page < 1:
            raise InputError("Use page numbers starting at 1")
        params = {}
        kind = TYPES.get(args.type)
        if kind:
            params["type"] = kind
        subject = None
        if args.subject:
            params["subject"], subject = SUBJECTS[args.subject]
        if args.fold_keyword and args.keyword is None:
            raise InputError("--fold-keyword requires --keyword")
        if args.keyword is not None:
            word = plain(args.keyword) if args.fold_keyword else args.keyword.strip()
            if not word or not word.isprintable() or not any(c.isalnum() for c in word):
                raise InputError("Include a word or number in the keyword")
            params["keyword"] = word
        params["page"] = args.page
        url += "?" + urlencode(params)
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=300_000,
                                            accept="application/json,*/*", expect_json=True)
        verify_url(url, final)
        payload = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)
        rows, total, pages, skipped = parse(payload, args.page, kind, subject)
        info = dict(meta(), page=args.page, pages=pages, total=total, returned=len(rows),
                    paging_complete=pages == 1, partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                    latest_data=max((r["published"] for r in rows), default=None), note=NOTE)
        if skipped:
            info["note"] += f" Skipped {len(skipped)} unverified or repeated notices. " + ", ".join(skipped)
            if not rows:
                return error_envelope(6, "Cannot verify any notices. " + info["note"], info)
        if not total:
            info["note"] = "No notices listed. Other updates unknown. " + NOTE
        return result_envelope(rows, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify Pharmac index: {exc}", meta())


def main(argv):
    data = lookup(argv)
    info = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], info["source_url"], file=sys.stderr)
    else:
        print(f"Pharmac | page {info['page']} of {info['pages']} | {info['returned']} of {info['total']} notices")
        print(info["note"])
        for row in data["results"]:
            print(row["published"], row["type"], row["title"], "updated " + row["updated"],
                  ", ".join(row["subjects"]) or "subject unknown", row["closing_label"] or "closing unknown",
                  row["url"], sep=" | ")
            if row["abstract"]:
                print(" ", row["abstract"])
        print(info["licence"], info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
