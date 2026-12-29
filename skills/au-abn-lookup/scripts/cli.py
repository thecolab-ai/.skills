#!/usr/bin/env python3
"""Read one current ABN details table from the Australian Government."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

OWNER = "Australian Government ABN Lookup"
ROOT = "https://abr.business.gov.au/"
LABELS = {
    "Entity name:": "entity_name",
    "ABN status:": "abn_status",
    "Entity type:": "entity_type",
    "Goods & Services Tax (GST):": "gst",
    "Main business location:": "main_business_location",
}
WARNING = "Partial online register. Details can lag the Australian Business Register."


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", fragment)).split())


def source_date(value):
    # Source month abbreviations are English even on non-English hosts.
    day, month, year = value.split()
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    if not re.fullmatch(r"[0-9]{1,2}", day) or not re.fullmatch("[0-9]{4}", year):
        raise ValueError("unexpected ABN date")
    return datetime(int(year), months.index(month) + 1, int(day)).date()


def business_names(tables):
    """Read the registered names separately from the obsolete trading names table."""
    matches = [t for t in tables if text(t).startswith("Business name(s) ")]
    if not matches:
        return None, []
    table, = matches
    header = [text(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    if header != ["Business name", "From"]:
        raise ValueError("unexpected business name headings")
    # The introductory text is above the header row.
    body = table.rsplit("</th>", 1)[1]
    names, skipped = [], []
    blocks = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
    if len(blocks) != body.count("<tr"):
        raise ValueError("incomplete business name table")
    for number, block in enumerate(blocks, 1):
        cells = [text(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", block, re.S)]
        try:
            name, since = cells
            if not name or block.count("<td") != 2 or block.count("</td>") != 2:
                raise ValueError("invalid business name row")
            names.append(dict(name=name, from_date=source_date(since).isoformat()))
        except ValueError:
            skipped.append(f"row {number}")
    if not names:
        raise ValueError("no readable registered business names in table")
    return names, skipped


def parse(page, abn, today, include_names=False):
    page = visible_html(page)
    page = re.sub(r"<!--.*?-->|<script\b[^>]*>.*?</script>", "", page, flags=re.I | re.S)
    heading, = re.findall(r"<h1>(.*?)</h1>", page, re.S)
    title = text(heading).split("Version:")[0].strip()
    if title in ("Invalid ABN", "Invalid ABN/ACN"):
        raise InvalidInput("ABN Lookup rejected this number. Registration unknown.")
    number = " ".join((abn[:2], abn[2:5], abn[5:8], abn[8:]))
    if title == "ABN not found":
        notices = [text(h) for h in re.findall(r"<h2>(.*?)</h2>", page, re.S)]
        if (notices != ["No record found matching ABN " + number] or "</html>" not in page
                or not re.search(r'<div class="process-message">\s*<h2>', page)
                or re.search(r"""<table\b|unavailable|unable to load|maintenance|\brel\s*=\s*['"]?next\b""", page, re.I)):
            raise ValueError("missing or mismatched ABN lookup notice")
        return None
    if title != "Current details for ABN " + number:
        raise ValueError("missing or mismatched current ABN heading")
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    details, = (t for t in tables if text(t).startswith("ABN details "))
    row = {"abn": abn}
    for block in re.findall(r"<tr\b[^>]*>(.*?)</tr>", details, re.S):
        label, = re.findall(r"<th\b[^>]*>(.*?)</th>", block, re.S)
        key = LABELS.get(text(label))
        if not key:
            continue
        value, = re.findall(r"<td\b[^>]*>(.*?)</td>", block, re.S)
        if key in row or not text(value):
            raise ValueError("duplicate or empty ABN field")
        row[key] = text(value)
    if not set(LABELS.values()).issubset(row):
        raise ValueError("missing ABN detail")
    if not row["abn_status"].startswith(("Active from ", "Cancelled from ")):
        raise ValueError("unexpected ABN status")
    source_date(row["abn_status"].split(" from ")[1])
    if row["gst"].startswith("Registered from "):
        source_date(row["gst"].removeprefix("Registered from "))
    elif row["gst"] != "Not currently registered for GST":
        raise ValueError("unexpected GST field")
    footer, = re.findall(r'<ul class="footer-dates">(.*?)</ul>', page, re.S)
    updated, extracted = [text(item) for item in re.findall(r"<li>(.*?)</li>", footer, re.S)]
    if not updated.startswith("ABN last updated: ") or not extracted.startswith("Record extracted: "):
        raise ValueError("source date labels changed")
    changed = source_date(updated.removeprefix("ABN last updated: "))
    stamp = source_date(extracted.removeprefix("Record extracted: "))
    if changed > stamp or (today - stamp).days < -1:
        raise ValueError("inconsistent ABN extraction date")
    row.update(abn_last_updated=changed.isoformat(), record_extracted=stamp.isoformat())
    if include_names:
        if (len(tables) != len(re.findall(r"<table\b", page)) or len(tables) != page.count("</table>")
                or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)):
            raise ValueError("incomplete or paged business name listing")
        row["business_names"], row["skipped_business_name_rows"] = business_names(tables)
    return row


def run(argv):
    url = ROOT

    def fail(code, message, exc=None):
        return error_envelope(code, message, provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))

    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("abn", help="11 digits, optional spaces")
        parser.add_argument("--business-names", action="store_true", help="include registered business names and start dates")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        abn = "".join(args.abn.split())
        if not re.fullmatch("[0-9]{11}", abn):
            raise InvalidInput("Provide an eleven-digit ABN")
        url = ROOT + "ABN/View?abn=" + abn
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"abr.business.gov.au"}, timeout=10,
                                            max_bytes=1_000_000, expect_json=False)
        target = urlsplit(final)
        if (target._replace(query="", fragment="").geturl() not in (ROOT + "ABN/View", ROOT + "ABN/View/")
                or parse_qsl(target.query, keep_blank_values=True) != [("abn", abn)]):
            raise ValueError("Unexpected ABN lookup redirect")
        page = raw.decode("utf-8")
        if "\ufffd" in page:
            raise ValueError("invalid character encoding")
        today = datetime.now(timezone.utc).date()
        row = parse(page, abn, today, args.business_names)
        if row is None:
            meta = provenance(url, OWNER)
            meta.update(total=0, paging_finished=True, warning="None listed for this ABN. Registration unknown.")
            return result_envelope([], meta)
        meta = provenance(url, OWNER, latest_data=row["record_extracted"])
        meta.update(total=1, paging_finished=True, warning=WARNING)
        if args.business_names:
            skipped = row["skipped_business_name_rows"]
            if row["business_names"] is None:
                meta["warning"] += " No registered business name table shown. Names unknown."
            if skipped:
                meta["warning"] += f" Skipped {len(skipped)} business name entries: {', '.join(skipped)}."
        if (today - datetime.fromisoformat(row["record_extracted"]).date()).days > 1:
            meta["warning"] += " Extraction is over one day old. Status may have changed."
        return result_envelope([row], meta)
    except InvalidInput as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc)
    except (ValueError, TypeError) as exc:
        return fail(6, f"Cannot verify ABN details: {exc}")


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    elif not result["results"]:
        print("{warning} {source_url} retrieved {retrieved_at}".format(**result["meta"]))
    else:
        row, = result["results"]
        meta = result["meta"]
        print(f"ABN {row['abn']} · {row['entity_name']} · {row['entity_type']}")
        print(f"ABN status: {row['abn_status']}\nGST: {row['gst']}\nMain business location: {row['main_business_location']}")
        for item in row.get("business_names") or []:
            print(f"Business name: {item['name']} from {item['from_date']}")
        print(f"Updated {row['abn_last_updated']} · extracted {row['record_extracted']} · retrieved {meta['retrieved_at']}")
        print(f"{meta['warning']}\n{meta['source_url']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
