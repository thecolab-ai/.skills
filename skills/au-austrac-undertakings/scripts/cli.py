#!/usr/bin/env python3
"""Read ongoing and concluded enforceable undertakings published by AUSTRAC."""
import argparse
import html
import unicodedata
from datetime import datetime, timedelta, timezone
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

URL = "https://www.austrac.gov.au/about-us/record-our-actions/enforcement-actions-taken/enforceable-undertakings"
LICENCE = "© AUSTRAC for the Commonwealth of Australia 2026. CC BY 4.0 with exceptions."
LISTS = ("Ongoing", "Concluded")
INACTIVE = re.compile(r"<(?:s|strike|del|script|template|noscript)\b|\bhidden\b|display\s*:\s*none|"
                      r"line-through|visibility\s*:\s*collapse|<!--|\ufffd|\x00", re.I)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested resource")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def name_key(text):
    text = plain(text).replace("&", " and ")
    return " ".join(re.sub(r"[()\[\],.]", " ", text).split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


class PaginationCheck(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if tag in {"a", "link", "area"}:
            for name, value in attrs:
                if name == "rel" and "next" in (value or "").casefold().split():
                    raise ValueError("Unexpected pagination on AUSTRAC register")


def parse_row(raw, section, updated):
    if (INACTIVE.search(unescape(raw)) or raw.count("<td") != 2 or raw.count("</a>") != 1
            or not re.fullmatch(r"<tr[^>]*>\s*<td>.*?</td>\s*<td>[^<]+</td>\s*</tr>", raw, re.S)):
        raise ValueError("Unverified row")
    cell, year = re.findall(r"<td>(.*?)</td>", raw, re.S)
    link = re.fullmatch(r'\s*<a href="([^"]+)"[^>]*>([^<]+)</a>\s*(?:&nbsp;)?\s*\(PDF,[^<]*\)\s*', cell, re.S)
    if not link or not re.fullmatch(r"(?:19|20)[0-9]{2}", year) or int(year) > updated.year:
        raise ValueError("Missing organisation or commencement year")
    name = " ".join(unescape(link[2]).split())
    href = unescape(link[1])
    if not name or not re.fullmatch(r"(?:https://www\.austrac\.gov\.au)?/sites/default/files/"
                                    r"\d{4}-\d{2}/[\w.%()-]+\.pdf", href, re.I):
        raise ValueError("Invalid publication link or name")
    size = re.search(r"\(PDF,\s*(\d+(?:\.\d+)?\s*[KM]B)\)\s*$", unescape(cell), re.I)
    return dict(organisation=name, year_commenced=int(year), section=section,
                pdf_url=urljoin(URL, href), pdf_size=" ".join(size[1].split()) if size else None)


def parse(page, today):
    page = visible_html(page)
    page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", page, flags=re.S | re.I)
    check = PaginationCheck()
    check.feed(page)
    check.close()
    canonical, = re.findall(r'rel="canonical" href="([^"]+)"', page)
    if (canonical.removesuffix("/") != URL or "</html>" not in page
            or re.search(r"""pager__item|[?&]page=\d|load more""", page, re.I)
            or page.count("<table") != 2 or page.count("</table>") != 2):
        raise ValueError("Incomplete, changed or paged AUSTRAC register")
    date_text, = re.findall(r'<div class="last-modified__date">\s*Last updated:\s*([^<]+)</div>', page)
    updated = datetime.strptime(date_text.strip(), "%d %b %Y").date()
    if updated > today:
        raise ValueError("Future register update")
    (wrapper, body), = re.findall(
        r'(<div class="margin-v-4 margin-horizontal"[^>]*>\s*<div class="container body-copy"[^>]*>\s*'
        r'<div class="field--view-mode--custom field field--name-body [^"]*"[^>]*>)(.*?)</div>', page, re.S)

    if INACTIVE.search(wrapper.replace("field--label-hidden", "")):
        raise ValueError("Inactive register")
    sections = re.split(r"<h2>([^<]+) enforceable undertakings</h2>", body)
    if sections[0].strip() or tuple(sections[1::2]) != LISTS:
        raise ValueError("Missing or changed register headings")
    rows, skipped, empty = [], [], []
    for section, block in zip(LISTS, sections[2::2]):
        (header, data), = re.findall(r"^\s*(.*?)<tbody>(.*?)</tbody>\s*</table>\s*$", block, re.S)
        if (INACTIVE.search(header) or f"list of {section.lower()} enforceable undertakings" not in header
                or not re.search(r"<table>\s*<thead>\s*<tr>\s*<th>Organisation</th>\s*"
                                 r"<th>Year commenced</th>\s*</tr>\s*</thead>\s*$", header)):
            raise ValueError(f"Unverified {section} table")
        pattern = re.compile(r"<tr\b[^>]*>.*?</tr>", re.S)
        items = pattern.findall(data)
        if pattern.sub("", data).strip() or len(items) != data.count("<tr"):
            raise ValueError(f"Incomplete {section} rows")
        if not items:
            empty.append(section)
        for index, raw in enumerate(items, 1):
            try:
                rows.append(parse_row(raw, section, updated))
            except ValueError as exc:
                # This is only a locator for the damaged row, never a verified match.
                label = re.search(r"<td\b[^>]*>(.*?)</td>", raw, re.S)
                text = unescape(re.sub(r"<[^>]*>", "", label[1])) if label else ""
                name = " ".join(text.split("(PDF,", 1)[0].split())
                skipped.append(dict(section=section, row=index, organisation=name or None, reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable undertakings")
    return updated.isoformat(), rows, skipped, empty


def run(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="Part of the published organisation name")
    parser.add_argument("--section", type=str.title, choices=LISTS)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "AUSTRAC", licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term = name_key(args.name or "")
        if args.name is not None and not any(c.isalnum() for c in plain(args.name)):
            raise Invalid("Enter part of an organisation name")
        page = fetch_text(URL, allowed_hosts={"www.austrac.gov.au"}, timeout=12, max_bytes=700000)
        # Allow today's date across mainland Australian time zones, including daylight saving.
        today = today or datetime.now(timezone(timedelta(hours=11))).date()
        stamp, rows, skipped, empty = parse(page, today)
        meta = provenance(URL, "AUSTRAC", licence=LICENCE, latest_data=stamp)
        if (today - datetime.fromisoformat(stamp).date()).days > 366:
            meta["warning"] = "Register over a year old. Status may be stale."
        selected = [r for r in rows if term in name_key(r["organisation"])
                    and (not args.section or args.section == r["section"])]
        if empty:
            meta["warning"] = f"Unverified empty section ({empty[0]}). Coverage unknown. " + meta.get("warning", "")
        meta.update(source_entries=len(rows) + len(skipped), total=len(selected), paging_finished=True,
                    partial=bool(skipped or empty), skipped_count=len(skipped), skipped=skipped)
        if not selected:
            if meta["partial"]:
                return error_envelope(6, "No verified match on a partial register", meta)
            raise Invalid("No matching undertaking in the selected list")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) or exc.status == 405 else 5
        return error_envelope(code, f"AUSTRAC request failed. {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, IndexError) as exc:
        return error_envelope(6, f"Cannot verify AUSTRAC undertakings. {exc}", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(URL, LICENCE)
        print("Updated", m.get("latest_data", "unknown"), "| retrieved", m["retrieved_at"])
        if m.get("warning"):
            print(m["warning"])
        if m.get("partial"):
            print("Partial register, skipped", m["skipped_count"], m["skipped"])
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print(m["total"], "matches | single page")
            for row in data["results"]:
                print(row["section"], row["organisation"], "commenced", row["year_commenced"], row["pdf_url"],
                      row["pdf_size"] or "size unknown", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
