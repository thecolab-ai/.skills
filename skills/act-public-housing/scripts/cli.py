#!/usr/bin/env python3
"""Read the ACT public housing and transfer waiting lists."""
import argparse
from datetime import datetime, timezone
import html
import unicodedata
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

URL = "https://www.act.gov.au/housing-planning-and-property/public-housing/waiting-lists-for-public-housing"
OWNER = "ACT Health and Community Services Directorate"
LICENCE = "© Australian Capital Territory, CC BY 4.0"
HEADINGS = {"housing": ("Waiting list", "Approved applications"),
            "transfer": ("Transfer list", "Number of applications")}
CATEGORIES = {"priority": "Priority", "high-needs": "High needs", "standard": "Standard"}
NOTICE = "Counts are approved applications. Average waiting times in days cannot predict individual waits."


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


def category_key(value):
    return plain(value).replace(" ", "-")


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def number(label):
    if not re.fullmatch(r"0|[1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+", label):
        raise ValueError("Invalid count or duration")
    return int(label.replace(",", ""))


def parse(page, now, skipped=None):
    page = visible_html(page)
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ("</html>" not in page or "<!--" in page or page.count("<table") != len(HEADINGS)
            or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\b)?(?:next|prev|previous)\b""", page, re.I)
            or page.count("</table>") != len(HEADINGS)):
        raise ValueError("Incomplete waiting list page")
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp)
    label, = re.findall(r"Waiting list numbers and waiting times were last updated on (\d+ \w+ \d{4})\.", text(page))
    updated = datetime.strptime(label, "%d %B %Y").date()
    if modified.tzinfo is None or modified > now or modified.astimezone(now.tzinfo).date() < updated:
        raise ValueError("Inconsistent page and waiting list dates")
    totals, results = {}, []
    for kind, table in zip(HEADINGS, re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S), strict=True):
        total, = re.findall(rf"approved applications on the {kind} waiting list: ([\d,]+)(?=\.? )", text(page))
        totals[kind] = number(total)
        lines = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
        if len(lines) != table.count("<tr") or len(lines) != 1 + len(CATEGORIES):
            raise ValueError("Missing or extra category")
        header = [text(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", lines[0], re.S)]
        if header != [*HEADINGS[kind], "Average waiting time (days)"]:
            raise ValueError("Changed waiting list columns")
        labels = {plain(f"{v} {kind}"): k for k, v in CATEGORIES.items()}
        cells = [[text(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)] for row in lines[1:]]
        names = [plain(values[0]) if values else "" for values in cells]
        verified = []
        counts = []
        for index, (row, values, name) in enumerate(zip(lines[1:], cells, names), 1):
            try:
                label, count, days = values
                if text(row) != " ".join(values).strip():
                    raise ValueError("Unexpected cell content")
                applications = number(count)
                # Even an ambiguous label contributes to the published table total.
                counts.append(applications)
                if name not in labels or names.count(name) != 1:
                    raise ValueError("Unknown or duplicate category")
            except ValueError as exc:
                title = values[0] if values and values[0] else "unknown category"
                skipped.append(f"{kind} row {index} ({title}): {exc}")
                continue
            try:
                average = number(days)
            except ValueError:
                average = None
            verified.append(dict(waiting_list=kind, category=labels[name], label=label,
                                 approved_applications=applications, average_days=average))
        subtotal = sum(counts)
        if not verified or subtotal > totals[kind] or (len(counts) == len(CATEGORIES) and subtotal != totals[kind]):
            raise ValueError("Cannot reconcile applications with published total")
        results.extend(verified)
    return results, totals, updated, stamp


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--category", type=category_key, choices=CATEGORIES)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.act.gov.au"}, timeout=15,
                                            max_bytes=500000, expect_json=False)
        if final != URL:
            raise ValueError("Waiting list page moved")
        page = raw.decode("utf-8")
        now = datetime.now(ZoneInfo("Australia/Sydney"))
        skipped = []
        rows, totals, updated, modified = parse(page, now, skipped)
        selected = [r for r in rows if not args.category or args.category == r["category"]]
        stale = (now.date() - updated).days > 125
        meta.update(as_at=updated.isoformat(), page_modified=modified, timezone=now.tzinfo.key,
                    retrieved_at=now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                    applications_all_categories=totals, matched=len(selected), total=len(rows) + len(skipped),
                    paging_complete=True, stale=stale, notice=("Older quarterly snapshot. " if stale else "") + NOTICE)
        if skipped:
            meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
            meta["notice"] += (f" Skipped {len(skipped)} rows. Full reconciliation unavailable. "
                               + " | ".join(skipped))
        if not selected:
            raise ValueError("No verifiable selected rows. " + meta["notice"])
        missing = [row["label"] for row in rows if row["average_days"] is None]
        if missing:
            meta["partial"] = True
            meta["notice"] += f" Unknown average waits ({len(missing)}): " + ", ".join(missing)
        payload = result_envelope(selected, meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        payload = error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, TypeError, AttributeError) as exc:
        payload = error_envelope(6, f"Cannot verify waiting lists: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(meta["notice"], "As at", meta["as_at"])
        print(OWNER, LICENCE, URL)
        print("Page modified", modified, "retrieved", meta["retrieved_at"])
        print("All categories | housing", totals["housing"], "| transfers", totals["transfer"])
        print(f"{meta['matched']}/{meta['total']} rows")
        for r in selected:
            print(r["label"], "| applications", r["approved_applications"], "| average days", r["average_days"] if r["average_days"] is not None else "unknown")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
