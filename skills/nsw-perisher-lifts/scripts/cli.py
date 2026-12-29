#!/usr/bin/env python3
"""Read the undated Perisher Lift Report."""
import unicodedata
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://www.perisher.com.au/reports-cams/reports/lift-report"
LICENCE = "Personal non-commercial use only. See https://www.perisher.com.au/terms-and-conditions"
NOTE = ("Report date and age unknown. Conditions may have changed. "
        "Listed Australia/Sydney hours appear even for closed lifts and do not confirm operation.")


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


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def cells(row):
    # The first heading cell has no closing td in the public report.
    return re.split(r"<t[dh]\b[^>]*>", row, flags=re.I)[1:]


def image_source(icon):
    match = re.search(r"""\ssrc\s*=\s*(["'])(.*?)\1""", icon, re.I)
    return html.unescape(match[2]) if match else None


def read_status(fragment, labels, legend=None):
    icons = re.findall(r"<img\b[^>]*>", fragment, re.I)
    if len(icons) != 1:
        raise ValueError("missing or ambiguous status")
    values = {clean(v).casefold() for _, v in re.findall(
        r"""\s(?:alt|title)\s*=\s*(["'])(.*?)\1""", icons[0], re.I) if clean(v)}
    if clean(fragment):
        values.add(clean(fragment).casefold())
    if len(values) != 1 or not values.issubset(labels):
        raise ValueError("unrecognised or conflicting status")
    status = labels[values.pop()]
    if legend and legend.get(image_source(icons[0]), status) != status:
        raise ValueError("status icon conflicts with its label")
    return status


def parse(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if re.search(r"<title>\s*(?:Just a moment|Access Denied|Attention Required)", page, re.I):
        raise nzfetch.Blocked("Challenge page")
    section = re.search(r"<h1\b[^>]*>\s*(Lifts expected to open(?:\s|&nbsp;)+(?:today|tomorrow)|Current Lift Status)\s*</h1>"
                        r"(.*?)This report reflects conditions", page, re.I | re.S)
    if not section or "</html>" not in page.lower():
        raise ValueError("Missing or incomplete lift report")
    body = section[2]
    if (re.search(r"""<link\b[^>]*\brel\s*=\s*["']?next\b""", page, re.I)
            or re.search(r"""<a\b[^>]*\brel\s*=\s*["']?next\b|\bclass=["'][^"']*\bpagination\b""", body, re.I)):
        raise ValueError("Unexpected pagination in lift report")
    legend_html = re.split(r"<table\b", body, 1, flags=re.I)[0]
    key = clean(legend_html)
    pairs = re.findall(r"([a-zA-Z ]+):\s*(\d+)", key)
    totals = {name.strip(): int(count) for name, count in pairs}
    labels = {name.casefold(): name for name in totals}
    if (len(labels) != len(pairs) or not {"open", "closed"}.issubset(labels)
            or re.sub(r"[a-zA-Z ]+:\s*\d+", "", key).strip(" |")):
        raise ValueError("Cannot verify report totals")
    legend = {}
    for icon in re.findall(r"<img\b[^>]*>", legend_html, re.I):
        source = image_source(icon)
        if source:
            status = read_status(icon, labels)
            if legend.setdefault(source, status) != status:
                raise ValueError("Conflicting icons in status legend")
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", body, re.I | re.S)
    if not tables or len(tables) != len(re.findall(r"<table\b", body, re.I)):
        raise ValueError("Missing or truncated lift tables")
    candidates, skipped, warnings = [], [], []
    total = 0
    for index, table in enumerate(tables, 1):
        rows = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.I | re.S)
        header = list(map(clean, cells(rows[0]))) if rows else []
        valid = (len(header) == 3 and header[0] and "\ufffd" not in header[0]
                 and header[1:] == ["Opens", "Closes"])
        if len(rows) < 2:
            if not valid or re.sub(r"<tr\b[^>]*>.*?</tr>|</?t(?:head|body)\b[^>]*>", "", table, flags=re.I | re.S).strip():
                raise ValueError("Unverified empty lift table")
            if any(totals.values()):
                warnings.append(f"{header[0]} has no lift rows listed")
        for pos, row in enumerate(rows[1:], 1):
            total += 1
            fields = cells(row)
            name = clean(fields[1]) if len(fields) >= 2 else ""
            label = f"table {index} row {pos} {name}".strip()
            if re.search(r"<[^>]*(?:\shidden\b|display\s*:\s*none|visibility\s*:\s*hidden)", row, re.I):
                skipped.append(f"{label}: hidden lift data")
                continue
            if not valid or len(fields) != 4 or not name or "\ufffd" in name:
                skipped.append(f"{label}: invalid heading, name or columns")
                continue
            try:
                status = read_status(fields[0], labels, legend)
            except ValueError as exc:
                skipped.append(f"{label}: {exc}")
                continue
            hours = {}
            for field, raw in zip(("opens", "closes"), fields[2:]):
                value = clean(raw)
                if not re.fullmatch(r"(?:0?[1-9]|1[0-2]):[0-5]\d\s*[AP]M", value, re.I):
                    warnings.append(f"{label}: {field} unknown")
                    value = None
                hours[field] = value
            candidates.append(dict(area=header[0], lift=name, report_status=status, **hours))
    counts = Counter((g["area"].casefold(), g["lift"].casefold()) for g in candidates)
    lifts = []
    for row in candidates:
        if counts[row["area"].casefold(), row["lift"].casefold()] != 1:
            skipped.append(f"{row['area']} {row['lift']}: duplicate lift")
        else:
            lifts.append(row)
    if not lifts:
        raise ValueError("No readable lifts in report")
    if not any(totals.values()):
        raise ValueError("Lift rows contradict zero totals")
    if Counter(row["report_status"] for row in lifts) != Counter(totals):
        warnings.append("Readable lift statuses disagree with the published totals")
    return lifts, dict(heading=clean(section[1]), total=total, published_totals=totals, skipped=skipped, skipped_count=len(skipped),
                       warnings=warnings, partial=bool(skipped or warnings), pages=1, paginated=False,
                       report_date=None, timezone="Australia/Sydney", note=NOTE)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--area", help="exact resort area, case insensitive")
    parser.add_argument("--lift", help="part of a lift name, case insensitive")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Perisher Blue Pty Ltd", licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if any(value is not None and not plain(value) for value in (args.area, args.lift)):
            raise InputError("Supply a nonblank area or lift")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.perisher.com.au"}, max_bytes=1500000, timeout=15)
        if final.partition("#")[0].removesuffix("/") != URL:
            raise ValueError("Unexpected source redirect")
        page = raw.decode("utf-8")
        meta = provenance(URL, "Perisher Blue Pty Ltd", licence=LICENCE)
        lifts, details = parse(page)
        meta.update(details)
        matches = [row for row in lifts
                   if (not args.area or plain(args.area) == plain(row["area"]))
                   and (not args.lift or plain(args.lift) in plain(row["lift"]))]
        meta["returned"] = len(matches)
        if not matches:
            if meta["partial"]:
                return error_envelope(6, "No match in readable rows of partial report", meta)
            raise InputError("No matching lift. Areas: " + ", ".join(sorted({g["area"] for g in lifts})))
        return result_envelope(matches, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.Blocked as exc:
        return error_envelope(4, "Perisher blocked or rate limited this request", meta, retry_after=exc.retry_after)
    except nzfetch.FetchError as exc:
        return error_envelope(5, "Perisher report unavailable", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, indent=2))
    elif "error" in data:
        print(f"{data['error']['message']} | {URL} | {m['retrieved_at']}", file=sys.stderr)
    else:
        print(f"Perisher | {URL} | retrieved {m['retrieved_at']}")
        print(m["heading"], m["note"])
        print(f"{m['returned']}/{m['total']} rows on one page. Published resort totals: {m['published_totals']}")
        if m["partial"]:
            print(f"PARTIAL: {m['skipped_count']} skipped | " + " | ".join(m["warnings"] + m["skipped"]))
        for row in data["results"]:
            print(f"{row['area']} | {row['lift']} | {row['report_status']} | "
                  f"{row['opens'] or 'unknown'} – {row['closes'] or 'unknown'}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
