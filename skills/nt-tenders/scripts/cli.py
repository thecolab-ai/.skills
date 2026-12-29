#!/usr/bin/env python3
"""Search current Northern Territory Government tender and quotation cards."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "tendersonline.nt.gov.au"
ROOT = "https://" + HOST
SOURCE = ROOT + "/Tender/Search/Current"
OWNER = "Northern Territory Government"
LICENCE = "Copyright NT Government. No general reuse grant identified."
ACST = timezone(timedelta(hours=9, minutes=30))
SIZE, MAX_PAGES = 20, 10
NOTE = ("Current is the NT list label. List update time, changes since retrieval and acceptance of bids "
        "are unknown. Check the linked notice and amendments. Closing times use ACST (UTC+09:30).")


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


def clean(text):
    return " ".join(unescape(text).split())


def card(block):
    if re.search(r"<(?:del|strike|s|template)\b|<[^>]*\shidden\b|display\s*:\s*none|line-through|\ufffd", block, re.I):
        raise ValueError("Unreadable or withdrawn notice")
    fields = re.findall(r'<p class="([^"]+)">([^<>]+)</p>', block)
    expected = ["tender-card__tender-number", "tender-card__agency-text", "general-badge me-auto",
                "tender-card__closing-date", "general-badge green-badge"]
    if [name for name, _ in fields] != expected or block.count("<p ") != len(expected):
        raise ValueError("Missing or changed tender fields")
    number, agency, category, closing, label = [clean(value) for _, value in fields]
    if label != "Current" or not re.fullmatch(r"(Tender|Quote) \S+", number) or not agency or not category:
        raise ValueError("Invalid notice")
    kind, ref = number.split()
    (path, title), = re.findall(r'<h3 class="tender-card__title">\s*<a href="'
                                r'(/Tender/Details/[1-9]\d*\?status=Current)">([^<>]+)</a>\s*</h3>', block)
    if not clean(title) or block.count("/Tender/Details/") != 1:
        raise ValueError("Check tender link")
    descriptions = re.findall(r'<div class="tender-card__description-text collapse"[^>]*>(.*?)</div>', block, re.S)
    if len(descriptions) > 1 or (not descriptions and "tender-card__description" in block):
        raise ValueError("Changed notice description")
    description = re.sub(r"<br\s*/?>", " ", descriptions[0] if descriptions else "", flags=re.I)
    description = re.sub(r"</?(?:strong|em|b|i|span)>", "", description, flags=re.I)
    if "<" in description or ">" in description:
        raise ValueError("Unexpected notice description markup")
    deadline = datetime.strptime(closing, "Closing %d/%m/%Y %I:%M %p ACST").replace(tzinfo=ACST)
    return dict(kind=kind, number=ref, title=clean(title), agency=agency, category=category,
                listed_as=label, closing_at=deadline.isoformat(), url=ROOT + path,
                description=clean(description) or None)


def check_url(requested, final):
    # Compare decoded pairs, retaining duplicate and blank parameters.
    expected, actual = urlsplit(requested), urlsplit(final)
    query = sorted(parse_qsl(expected.query, keep_blank_values=True))
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.rstrip("/") != expected.path.rstrip("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) != query):
        raise ValueError("Source changed the requested path or search parameters")


def page_rows(page, index, skipped=None, seen=None):
    header = re.match(r'\s*<div id="tender-search-results" data-total-records="(0|[1-9]\d*)">', page)
    if (not header or not page.rstrip().endswith("</div>")
            or page.count("<div") != page.count("</div>") or page.count("data-total-records") != 1):
        raise ValueError("Missing or incomplete current tender page")
    total = int(header[1])
    if not total and page[header.end():].strip() != "</div>":
        raise ValueError("Unexpected content in empty tender listing")
    if total and re.search(r"service unavailable|unable to load|under maintenance", page.rsplit("</p>", 1)[-1], re.I):
        raise ValueError("Outage message after tender listings")
    prefix, *blocks = page[header.end():].split('<div class="tender-card">')
    if (len(blocks) != min(SIZE, total - (index - 1) * SIZE)
            or re.sub(r"</?div>", "", prefix).strip() or total > SIZE * MAX_PAGES):
        raise ValueError("Incomplete tender list or too many pages")
    rows = []
    for pos, block in enumerate(blocks, 1):
        # A damaged card still occupies a page slot. Check readable identifiers
        # before skipping it so a repeat cannot displace another notice.
        label = re.search(r'<p class="tender-card__tender-number">([^<>]+)</p>', block)
        name = clean(label[1]) if label else ""
        if seen is not None:
            ref = re.fullmatch(r"(?:Tender|Quote) (\S+)", name)
            link = re.search(r'href="/Tender/Details/([1-9]\d*)\?status=Current"', block)
            for key, match in (("number", ref), ("url", link)):
                if match:
                    if (key, match[1]) in seen:
                        raise ValueError("Duplicate tender or repeated page")
                    seen.add((key, match[1]))
        try:
            rows.append(card(block))
        except ValueError:
            if skipped is None:
                raise
            title = re.search(r'<a href="/Tender/Details/[^"]+">([^<>]+)</a>', block)
            if not name and title:
                name = clean(title[1])
            skipped.append(f"Page {index} card {pos} {name}: invalid notice")
    return total, rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--find", help="Substring of title, agency, category, notice number or description")
    parser.add_argument("--json", action="store_true")
    pages, rows, skipped = [], [], []
    seen = set()
    total = None

    def metadata():
        meta = provenance(SOURCE, OWNER, licence=LICENCE)
        meta.update(latest_data=None, pages=pages, total=total, paging_complete=False, note=NOTE)
        if skipped:
            meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
        return meta

    try:
        args = parser.parse_args(argv)
        term = plain(args.find)
        if args.find is not None and not term:
            raise InputError("Supply a non-blank search")
        while total is None or len(rows) + len(skipped) < total:
            index = len(pages) + 1
            url = f"{ROOT}/Tender/SearchResults/Current?page={index}&size={SIZE}"
            body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000,
                                                 expect_json=False)
            check_url(url, final)
            before = len(skipped)
            count, batch = page_rows(body.decode("utf-8"), index, skipped, seen)
            if total is not None and total != count:
                raise ValueError("Tender count changed during retrieval")
            total = count
            pages.append(dict(url=url, count=len(batch) + len(skipped) - before,
                              retrieved_at=datetime.now(timezone.utc).isoformat()))
            rows.extend(batch)
        now = datetime.now(ACST)
        selected = []
        for row in rows:
            matches = [key for key in ("number", "title", "category", "agency", "description")
                       if term and term in plain(row[key])]
            if term.startswith(plain(row["kind"]) + " ") and plain(row["kind"] + " " + row["number"]).startswith(term):
                matches.append("number")
            if not term or matches:
                row["matched_fields"] = matches
                row["deadline_passed_at_retrieval"] = datetime.fromisoformat(row["closing_at"]) <= now
                selected.append(row)
        meta = metadata()
        meta.update(paging_complete=True, matched=len(selected))
        if not total:
            meta["note"] += " No current tenders listed. Future opportunities unknown."
        elif skipped and not selected:
            return error_envelope(6, "Cannot verify matches in incomplete tender cards", meta)
        elif not selected:
            return error_envelope(2, "No current notice matched the search", meta)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), metadata())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), metadata(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Check NT current listings: {exc}", metadata())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
        return data.get("error", {}).get("code", 0)
    if data["meta"].get("skipped"):
        print("Skipped", data["meta"]["skipped_count"], *data["meta"]["skipped"], sep=" | ", file=sys.stderr)
    if "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} · {SOURCE} · retrieved {meta['retrieved_at']}")
        print(f"{meta['matched']} of {meta['total']} · {len(meta['pages'])} pages complete")
        print(meta["note"])
        for row in data["results"]:
            print(row["kind"], row["number"], row["title"])
            print(row["agency"], row["category"], sep=" · ")
            if "description" in row["matched_fields"]:
                print("Description match ·", row["description"])
            print("Closing", row["closing_at"], "DEADLINE PASSED" if row["deadline_passed_at_retrieval"] else "")
            print(row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
