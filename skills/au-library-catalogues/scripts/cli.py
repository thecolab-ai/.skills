#!/usr/bin/env python3
"""Read the first page of public Spydus keyword results."""
import argparse
import html
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

LIBRARIES = {
    "monash": ("monlib.spydus.com", "Monash Public Library Service"),
    "campbelltown": ("campbelltown.spydus.com", "Campbelltown Library"),
}
HOME = "https://monlib.spydus.com/cgi-bin/spydus.exe/MSGTRNGEN/OPAC/HOME"
NOTICE = ("First keyword page only. Counts are catalogue-wide for that record. "
          "Missing counts mean unknown. No stock timestamp or branch availability supplied.")


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    # Compare decoded pairs including repeats, allowing reordered or re-encoded parameters.
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(expected.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Redirect changed the source or request parameters")
    return body.decode("utf-8", "replace")


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", markup)).split())


def single(pattern, text):
    hits = re.findall(pattern, text, re.S)
    if len(hits) != 1:
        raise ValueError("Missing or repeated catalogue field")
    return hits[0]


def record(card, index):
    title = plain(single(rf'<legend class="visually-hidden">List view record {index}: (.*?)</legend>', card))
    kind = plain(single(r'<div class="recfrmt-icon [^>]*role="tooltip"[^>]*title="([^"]+)"', card))
    details = single(r'<div class="card-text recdetails">(.*?)</div>', card)
    details = plain(details.replace("</span><span class=\"d-block\">", " | "))
    if not title or not kind:
        raise ValueError("Missing catalogue title or format")
    labels = [plain(t) for t in re.findall(r'<span class="availability-text">(.*?)</span>', card, re.S)]
    values = [plain(t) for t in re.findall(r'<span class="availability-val">(.*?)</span>', card, re.S)]
    available = copies = reserved = None
    if labels or values:
        required = {"Available:", "Copies:"}
        if (set(labels) not in (required, required | {"Reserved:"})
                or len(set(labels)) != len(labels) or len(labels) != len(values)
                or not all(v.isdecimal() for v in values)):
            raise ValueError("Unexpected availability labels or counts")
        counts = dict(zip(labels, map(int, values)))
        available, copies = counts["Available:"], counts["Copies:"]
        reserved = counts.get("Reserved:")
        if available > copies:
            raise ValueError("Available count exceeds copies")
    return dict(position=index, title=title, format=kind, details=details or None,
                available=available, copies=copies, reserved=reserved)


def search_heading(text):
    # Spydus can insert spaces on either side of a Han, kana or Hangul character.
    cjk = (r"[\u3041-\u309f\u30a1-\u30ff\u31f0-\u31ff\u3400-\u4dbf\u4e00-\u9fff"
           r"\u1100-\u11ff\u3131-\u318e\uac00-\ud7a3\uf900-\ufaff\U00020000-\U000323af]")
    return re.sub(rf"(?<={cjk}) | (?={cjk})", "", unicodedata.normalize("NFC", text.casefold()))


def parse(page, library, query):
    page = visible_html(page, keep_scripts=True)
    if "\ufffd" in page:
        raise ValueError("Unreadable catalogue response")
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    visible = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    heading = plain(single(r"<title>(.*?)</title>", visible))
    expected = f"Anywhere: {query} (Keywords)"
    if heading == f"Result | {library}":
        main = single(r"<main\b[^>]*>(.*?)</main>", visible)
        alert = single(r'<div class="alert alert-info" role="alert">(.*?)</div>', main)
        message = f"Sorry, your search for {expected} did not find any records."
        # A keyword such as "unavailable" can also occur in the echoed query.
        outside_alert = visible.replace(alert, "")
        # A complete, query-specific miss can also appear without a count script.
        counts = re.findall(r"\bvar\s+searchCount\s*=\s*([^;]*);", page)
        declarations = re.findall(r"\bvar\s+searchCount\b", page)
        if ("</html>" not in visible or search_heading(plain(alert)) != search_heading(message)
                or re.search(r"""rel\s*=\s*(?:["'][^"']*\bnext\b|next\b)|card-list|Showing """, outside_alert, re.I)
                or re.search(r'unavailable|unable to load|failed to load|maintenance|alert-danger', main.replace(alert, ""), re.I)
                or len(declarations) != len(counts) or counts not in ([], ["0"])):
            raise ValueError("Unverified catalogue miss")
        return [], 0, []
    if re.search(r"""class\s*=\s*['"][^'"]*\balert-danger\b""", visible, re.I):
        raise ValueError("Catalogue reports an error")
    echoed = plain(single(r"<h1>(.*?)</h1>", visible))
    if heading != f"Search results | {library}" or search_heading(echoed) != search_heading(expected):
        raise ValueError("Unexpected library, search or results page")
    last, total = single(r">Showing 1(?: - ([\d,]+))? of ([\d,]+)</div>", visible)
    last, total = int((last or "1").replace(",", "")), int(total.replace(",", ""))
    cards = re.findall(r'<fieldset class="card card-list">(.*?)</fieldset>', visible, re.S)
    if (not 1 <= last <= total or last != len(cards) or "</html>" not in visible
            or int(single(r"var searchCount\s*=\s*(\d+);", page)) != total):
        raise ValueError("Truncated or inconsistent first results page")
    rows, skipped = [], []
    for i, card in enumerate(cards, 1):
        try:
            rows.append(record(card, i))
        except ValueError:
            label = re.search(r"List view record \d+: (.*?)</legend>", card, re.S)
            skipped.append(f"#{i} " + (plain(label[1]) if label else "unknown title"))
    if not rows:
        raise ValueError(f"No verifiable records. Skipped {len(skipped)}: " + ", ".join(skipped))
    return rows, total, skipped


def search(args, meta):
    host, name = LIBRARIES[args.library]
    # Spydus can return a much narrower set for typographic dashes.
    query = unicodedata.normalize("NFC", " ".join(args.keywords.split()))
    query = re.sub(r"[\u2010-\u2015\u2212]", "-", query).translate(str.maketrans("‘’“”", "''\"\""))
    if not 1 <= len(query) <= 200 or not any(c.isalnum() for c in query):
        raise InvalidInput("Supply title or author keywords with letters or numbers, up to 200 characters")
    url = f"https://{host}/cgi-bin/spydus.exe/ENQ/OPAC/BIBENQ?" + urlencode({
        "ENTRY": query, "ENTRY_NAME": "BS", "ENTRY_TYPE": "K", "SORTS": "SQL_REL_BIB",
    })
    meta.update(source_url=url, publisher=name)
    page = fetch_text(url, allowed_hosts=[host], timeout=12, max_bytes=2000000)
    rows, total, skipped = parse(page, name, query)
    meta.update(retrieved_at=provenance(url, name)["retrieved_at"], warning=NOTICE,
                total=total, returned=len(rows), paging_finished=len(rows) + len(skipped) == total,
                partial=len(rows) < total, skipped_count=len(skipped), skipped=skipped)
    if skipped:
        meta["warning"] += f" Skipped {len(skipped)}: " + ", ".join(skipped)
    if not rows:
        meta["warning"] = "No records listed for these keywords. Wider holdings unknown. " + NOTICE
    return result_envelope(rows, meta)


def display(out):
    m = out["meta"]
    print(f"{m['publisher']} | {m['returned']} of {m['total']} | retrieved {m['retrieved_at']}")
    print(m["warning"])
    for row in out["results"]:
        stock = "unknown" if row["copies"] is None else f"{row['available']} of {row['copies']}"
        reserved = "" if row["reserved"] is None else f" | reserved {row['reserved']}"
        print(f"{row['position']}. {row['title']} ({row['format']}) | available {stock}{reserved}")
        if row["details"]:
            print("  " + row["details"])
    print(m["source_url"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--library", required=True, choices=LIBRARIES)
    p.add_argument("--keywords", required=True, help="Title or author terms")
    p.add_argument("--json", action="store_true")
    meta = provenance(HOME, "Monash Public Library Service and Campbelltown Library",
                      licence="© 2024 Civica Pty Ltd. All rights reserved.")
    try:
        out = search(p.parse_args(argv), meta)
    except InvalidInput as exc:
        out = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        out = error_envelope(code, f"Network error, try a home connection: {exc}", meta,
                             retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        out = error_envelope(6, f"Cannot verify library results: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif "error" in out:
        print(out["error"]["message"], file=sys.stderr)
    else:
        display(out)
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
