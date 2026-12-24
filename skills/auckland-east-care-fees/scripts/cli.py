#!/usr/bin/env python3
"""Read East Care urgent care and ACC rate tables in Howick, Auckland."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "eastcare.co.nz"
URL = "https://eastcare.co.nz/fees/"
OWNER = "East Care Accident & Medical Clinic"
NOTE = ("NZD, Pacific/Auckland. Page modification date only. Current rates and base rate after 11pm unknown. "
        "Rows may overlap. No eligibility or final charge inferred.")
TABLES = {
    "urgent": ("Urgent care fees", ["Mon – Fri 7am – 5 pm", "Mon – Fri 5pm – 11pm, weekends, public holidays"],
               {"0 – 13 years", "14 – 17 years", "18+ years", "CSC Holder", "Change of Dressing"}),
    "acc": ("ACC fees", ["Monday – Sunday 7 am – 11 pm"],
            {"0 – 13 years", "14 + years", "Follow up visit", "CSC Holder", "Change of Dressing"}),
}


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def table_rows(body, hours, labels):
    header, = re.findall(r"<thead><tr>(.*?)</tr></thead>", body, re.S)
    cols = [clean(cell) for cell in re.findall(r"<th>(.*?)</th>", header, re.S)]
    if cols != ["Age", *hours] or "rowspan" in body or "colspan" in body:
        raise ValueError("Unexpected time bands")
    records, = re.findall(r"<tbody>(.*?)</tbody>", body, re.S)
    rows = []
    for record in re.findall(r"<tr>(.*?)</tr>", records, re.S):
        cells = [clean(cell) for cell in re.findall(r"<td>(.*?)</td>", record, re.S)]
        if len(cells) != len(cols) or record.count("</td>") != len(cols):
            raise ValueError("Missing or extra fee column")
        rates = {hour: value if re.fullmatch(r"Free|\$\d+(?:\.\d{2})?", value) else None
                 for hour, value in zip(hours, cells[1:], strict=True)}
        rows.append(dict(label=cells[0], rates=rates))
    if ({r["label"] for r in rows} != labels or len(rows) != len(labels)
            or body.count("<tr") != len(rows) + 1 or body.count("<td") != len(rows) * len(cols)):
        raise ValueError("Incomplete rate table")
    return rows


def parse(page):
    if "</html>" not in page or "�" in page:
        raise ValueError("Incomplete fee page")
    empty_page.no_next_page(page)
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp)
    if modified.tzinfo is None or modified > datetime.now(timezone.utc):
        raise ValueError("Unverifiable page timestamp")
    sections = re.split(r"<h3\b[^>]*>(.*?)</h3>", page, flags=re.S)
    found, rows = set(), []
    for title, block in zip(sections[1::2], sections[2::2]):
        for key, (heading, hours, labels) in TABLES.items():
            if clean(title) == heading:
                table, = re.findall(r'<table class="fees-table"[^>]*>(.*?)</table>', block, re.S)
                found.add(key)
                rows.extend(dict(service=key, **r) for r in table_rows(table, hours, labels))
    if found != set(TABLES) or page.count('class="fees-table"') != len(TABLES):
        raise ValueError("Missing or repeated table")
    block, = re.findall(r'id="public-holidays"[^>]*><div class="elementor-widget-container">(.*?)</div>', page, re.S)
    notes = [clean(n) for n in re.findall("<p>(.*?)</p>", block, re.S)]
    if ([n.partition(":")[0] for n in notes] != ["Public Holidays", "After 11pm", "Non-residents", "Payment terms"]
            or any(not re.search(r"\$\d+", n) for n in notes[:3])
            or any(not n.partition(":")[2].strip() for n in notes) or clean(block) != " ".join(notes)):
        raise ValueError("Unverified surcharge notes")
    extra, = re.findall(r"<p><strong>Additional ACC Fees:</strong>(.*?)</p><ul>(.*?)</ul>", page, re.S)
    items = [clean(li) for li in re.findall("<li>(.*?)</li>", extra[1], re.S)]
    if not clean(extra[0]) or not all(items) or len(items) < 4 or " ".join(items) != clean(extra[1]):
        raise ValueError("Incomplete ACC extras")
    notes.append("Additional ACC Fees: " + clean(extra[0]) + " " + ", ".join(items))
    return stamp, rows, notes


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--service", choices=TABLES)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=700000, same_page=True)
        stamp, rows, notes = parse(page)
        selected = [r for r in rows if not args.service or args.service == r["service"]]
        unknown = [dict(service=r["service"], label=r["label"], hours=h) for r in selected
                   for h, amount in r["rates"].items() if amount is None]
        if not any(amount for r in selected for amount in r["rates"].values()):
            raise ValueError("No verifiable rates in selection")
        incomplete = len({(u["service"], u["label"]) for u in unknown})
        warning = f"Partial rates. {incomplete} rows have unknown prices. " if unknown else ""
        meta = provenance(URL, OWNER, latest_data=stamp)
        meta.update(total=len(rows), returned=len(selected), paging_complete=True, currency="NZD",
                    timezone="Pacific/Auckland", notes=notes, warning=warning + NOTE,
                    partial=bool(unknown), incomplete_rows=incomplete, unknown_rates=unknown)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify East Care fees ({exc})", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "|", meta["returned"], "of", meta["total"], "rows | page modified", meta["latest_data"])
        print(meta["warning"])
        for row in data["results"]:
            print(row["service"].upper(), row["label"], "|", " | ".join(f"{h} {p or 'unknown'}" for h, p in row["rates"].items()))
        print(*meta["notes"], sep="\n")
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
