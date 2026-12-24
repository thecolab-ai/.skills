#!/usr/bin/env python3
"""Read the fee tables published by the Nursing Council of New Zealand."""
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.nursingcouncil.org.nz"
URL = "https://www.nursingcouncil.org.nz/Public/NCNZ/Registration-section/Fees.aspx"
OWNER = "Nursing Council of New Zealand"
NOTE = "Fee table effective date and GST treatment unknown. The Gazette notice year does not date these tables."


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def table_rows(table, section, skipped):
    records = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (len(records) < 2 or len(records) != table.count("<tr") or len(records) != table.count("</tr>")
            or re.search(r"rowspan|colspan", table)
            or [clean(s) for s in re.findall(r"<th\b[^>]*>(.*?)</th>", records[0], re.S)] != ["Service", "Fee payable"]):
        raise ValueError(f"Unexpected columns in {section}")
    rows = []
    for i, record in enumerate(records[1:], 1):
        fields = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", record, re.S)]
        if (len(fields) != 2 or record.count("<td") != 2 or record.count("</td>") != 2 or not fields[0]
                or not re.fullmatch(r"\$(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}", fields[1])):
            skipped.append(f"{section} row {i}: {(fields and fields[0]) or 'unreadable service'}")
            continue
        rows.append(dict(section=section, service=fields[0], fee_payable=fields[1]))
    return rows


def schedule(page):
    if "</html>" not in page or "�" in page:
        raise ValueError("Incomplete fee page")
    empty_page.no_next_page(page)
    nav, = re.findall(r'<nav class="jump-links" aria-label="Fees page navigation">(.*?)</nav>', page, re.S)
    keys = re.findall(r'href="#([a-z-]+)"', nav)
    blocks = re.findall(r'<h[12](?: id="([a-z-]+)")?>(.*?)</h[12]>\s*<table class="feestable">(.*?)</table>',
                        page.split(nav + "</nav>", 1)[1], re.S)
    if (len(keys) < 2 or keys[0] != "apc-fees" or len(set(keys)) != len(keys)
            or len(keys) != page.count("<table") or [k for k, _, _ in blocks] != ["", *keys[1:]]):
        raise ValueError("Fee sections do not match page navigation")
    note, = re.findall(r"</table>\s*<p>(.*?)</p>\s*<h2 id=", page, re.S)
    if "APC" not in clean(note) or not clean(blocks[0][1]).startswith("Annual practising certificates"):
        raise ValueError("Missing practising certificate conditions")
    notice, = re.findall(r'href="(https://gazette\.govt\.nz/notice/id/\d{4}-sl\d+/pdf)"[^>]*>([^<]+)</a>', page)
    rows, skipped = [], []
    for _, title, table in blocks:
        if not clean(title) or "<table" in title:
            raise ValueError("Missing section heading")
        rows.extend(table_rows(table, clean(title), skipped))
    if not rows:
        raise ValueError("No readable fees")
    return rows, skipped, clean(note), notice


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--section", help="part of published section heading, or APC")
    parser.add_argument("--service", help="part of published service label")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if any(s is not None and not plain(s) for s in (args.section, args.service)):
            raise Invalid("Supply non-blank search text")
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=600000, same_page=True)
        rows, skipped, note, notice = schedule(page)
        section = plain(args.section)
        if section == "apc":
            section = "annual practising certificates"
        service = plain(args.service)
        matches = [r for r in rows if section in plain(r["section"]) and service in plain(r["service"])]
        if not matches:
            if skipped:
                raise ValueError("No verified match in partial table. Skipped " + ", ".join(skipped))
            raise Invalid("No matching fee in published tables. Omit filters for all sections.")
        meta = provenance(URL, OWNER, licence="© Nursing Council of New Zealand. Reuse licence unknown.")
        meta.update(currency="NZD", timezone="Pacific/Auckland", notice_url=notice[0], notice_title=clean(notice[1]),
                    apc_note=note, total=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, warning=NOTE)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Council fee schedule ({exc})", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "| NZD |", meta["returned"], "of", meta["total"], "fees on one page")
        print(NOTE, meta["notice_title"], meta["notice_url"])
        print(meta["apc_note"])
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"], sep="\n")
        for r in data["results"]:
            print(r["section"], r["service"], r["fee_payable"], sep=" | ")
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
