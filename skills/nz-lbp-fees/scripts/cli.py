#!/usr/bin/env python3
"""Canonical Python CLI for nz-lbp-fees."""
from __future__ import annotations

import unicodedata
import argparse
import html
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
import json
import sys

from provenance import error_envelope, provenance, result_envelope
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch
import nztime

SOURCE_URL = "https://www.lbp.govt.nz/become-an-lbp/application-cost/"
PUBLISHER = "Ministry of Business, Innovation and Employment"
LICENCE = "Crown copyright with exceptions, acknowledge the source and copyright status"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


HEADERS = ["Licensing class", "Standard assessment fee (one AoP)",
           "Standard assessment fee (two or more AoPs)", "Streamlined assessment fee"]
FIELDS = ["licensing_class", "standard_one_aop", "standard_multiple_aops", "streamlined"]
MONEY = r"\$(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)\.[0-9]{2}"
HIDDEN = re.compile(r"<(?:del|s|strike|template)\b|\bhidden\b|display\s*:\s*none|line-through|"
                    r"\b(?:row|col)span\b", re.I)
COMBINED = "Carpentry and Site AoP 1 combined"
CONDITION = ("Both licence classes must be applied for at the same time and assessed "
             "through the standard application pathway.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def table_rows(body, combined, meta):
    rows = re.findall(r"<tr\b.*?</tr>", body, re.S)
    if (not rows or len(rows) != body.count("<tr") or len(rows) != body.count("</tr>")
            or re.sub(r"<tr\b.*?</tr>", "", body, flags=re.S).strip()):
        raise ValueError("Incomplete table")
    parsed = [[clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)] for row in rows]
    counts = Counter(c[0].casefold() for c in parsed if c and c[0])
    good, skipped = [], []
    for pos, (row, cells) in enumerate(zip(rows, parsed), 1):
        name = cells[0] if cells else None
        if (len(cells) != 4 or not name or "�" in name or HIDDEN.search(row)
                or row.count("<td") != 4 or row.count("</td>") != 4 or "<th" in row
                or counts[name.casefold()] != 1):
            skipped.append(dict(row=pos, label=name, reason="Damaged, repeated or hidden row"))
            continue
        result = dict(zip(FIELDS, cells))
        unknown = []
        for field in FIELDS[1:]:
            value = result[field]
            if value != "not applicable" and not re.fullmatch(MONEY, value):
                unknown.append(dict(column=field, source_text=value or None))
                result[field] = None
        if re.search(r"\bcombined\b", name, re.I):
            if not (re.search(r"\bcarpentry\b", name, re.I) and re.search(r"\bsite aop 1\b", name, re.I)):
                skipped.append(dict(row=pos, label=name, reason="Unrecognised combined licence classes"))
                continue
            if cells[1] != combined:
                result["standard_one_aop"] = None
                unknown.append(dict(column=FIELDS[1], reason="Table and combined fee note disagree"))
            result["condition"] = CONDITION
        result["unknown"] = unknown
        good.append(result)
    if sum("condition" in row for row in good) != 1:
        meta["warnings"].append("Combined assessment row missing or ambiguous. Verify with MBIE.")
    if not good:
        raise ValueError("No verifiable licensing classes")
    meta.update(total=len(rows), skipped=skipped, skipped_count=len(skipped), paging_complete=True)
    return good


def parse(page, query, meta):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    modified = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").date()
    age = (nztime.now().date() - modified).days
    if age < 0:
        raise ValueError("Future page date")
    article, = re.findall(r'<article id="main-article".*?</article>', page, re.S)
    if (article.count("<table") != 1 or article.count("</table>") != 1
            or re.search(r'load more|next page', article, re.I)):
        raise ValueError("Check for paging or additional tables")
    empty_page.no_next_page(article)
    before, body, after = re.split(r"</?tbody>", article)
    headers = [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", before, re.S)]
    if (headers != HEADERS or HIDDEN.search(before + after)
            or "<h1>Application costs</h1>" not in before or "</table>" not in after):
        raise ValueError("Hidden content or changed columns")
    intro, notes = clean(before), clean(after)
    if ("All fees include GST." not in intro or "All licence classes except for Carpentry" not in intro
            or CONDITION not in notes or "face-to-face interview" not in notes or "will incur extra costs" not in notes):
        raise ValueError("Verify GST, AoP, combined assessment or interview terms")
    application, = re.findall(r"<li>An application fee of (" + MONEY + r")</li>", before)
    if any(v != application for v in re.findall(r"An application fee of (\S+)", notes)):
        raise ValueError("Check conflicting application fees")
    combined, = re.findall(r"combined assessment fee of (" + MONEY + r") \(including GST\)", notes)
    meta.update(latest_data=modified.isoformat(), currency="NZD", gst="All fees include GST.",
                application_fee=application, assessment_columns=dict(zip(FIELDS, headers)),
                note="Carpentry has no AoPs. Face-to-face interviews cost extra. Amount unknown.",
                warnings=["Page over a year old. Check for changes."] if age > 365 else [])
    rows = table_rows(body, combined, meta)
    matches = [r for r in rows if query in plain(r["licensing_class"])]
    meta.update(returned=len(matches), partial=bool(meta["warnings"] or meta["skipped"]
                                                   or any(r["unknown"] for r in matches)))
    if not matches:
        return error_envelope(6 if meta["skipped"] else 2, "No verified matching class", meta)
    return result_envelope(matches, meta)


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--class", dest="name", help="Part of a licensing class name")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        query = plain(args.name)
        if args.name is not None and not query:
            raise InputError("Supply a nonblank class")
        page = nzfetch.fetch_text(SOURCE_URL, allowed_hosts={"www.lbp.govt.nz"}, same_page=True)
        return parse(page, query, provenance(SOURCE_URL, PUBLISHER, licence=LICENCE))
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify application costs ({exc})", meta)


def main(argv):
    result = lookup(argv)
    m = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], SOURCE_URL, m.get("skipped", ""), file=sys.stderr)
    else:
        print(PUBLISHER, "© Crown copyright", SOURCE_URL)
        print("Modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print("NZD application fee", m["application_fee"], m["gst"], m["note"])
        print(m["returned"], "matches of", m["total"], "rows on one page")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"], *m["warnings"])
        print(" | ".join(HEADERS))
        for row in result["results"]:
            print(" | ".join(row[k] or "unknown" for k in FIELDS))
            if "condition" in row:
                print(row["condition"])
            for warning in row["unknown"]:
                print("Unknown", warning)
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
