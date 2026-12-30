#!/usr/bin/env python3
"""Read the NZRAB architect register by name or registration number."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.nzrab.nz"
SEARCH = ROOT + "/Search/Architect.aspx"
OWNER = "New Zealand Registered Architects Board"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch_text(url):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.nzrab.nz"}, timeout=12, max_bytes=500_000)
    requested, received = urlsplit(url), urlsplit(final)
    expected_query = sorted(parse_qsl(requested.query, keep_blank_values=True))
    if (received.scheme != requested.scheme or received.netloc != requested.netloc
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or sorted(parse_qsl(received.query, keep_blank_values=True)) != expected_query):
        raise ValueError("Redirect changed the source path or query")
    return raw.decode("utf-8", "replace")


def fetch(url):
    body = fetch_text(url)
    if "</html>" not in body:
        raise ValueError("Incomplete or corrupt NZRAB page")
    body = re.sub(r"<!--.*?-->|<script\b.*?</script>|<style\b.*?</style>", "", body, flags=re.I | re.S)
    if re.search(r"<(?:title|h1)\b[^>]*>[^<]*\b(?:maintenance|unavailable|access denied|unable to load)\b",
                 body, re.I):
        raise ValueError("Source unavailable")
    return body


def field(pattern, body):
    values = re.findall(pattern, body, re.S)
    if len(values) != 1:
        raise ValueError("Missing or repeated NZRAB field")
    return values[0]


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def alternate_name(term):
    # The register distinguishes typographic punctuation and diacritics.
    value = unicodedata.normalize("NFKD", term)
    value = "".join(c for c in value if not unicodedata.combining(c))
    value = re.sub(r"[‘’ʻʼ＇]", "'", value)
    value = re.sub(r"[‐‑‒–—―−]", "-", value)
    value = " ".join(value.split())
    if value == term and re.fullmatch(r"[Oo][A-Z][a-z]+", term):
        value = term[0] + "'" + term[1:]
    return value


def display(text):
    value = " ".join(html.unescape(text).split())
    if not value or "\ufffd" in value:
        raise ValueError("Empty NZRAB field")
    return value


def has_more(body, suffix):
    pager = field(r'SearchLv_DataPager' + suffix + r'">(.*?)</nav>', body)
    if field(r'<span class="active">(\d+)</span>', pager) != "1":
        raise ValueError("Expected first page of architects")
    last = field(r'<a ([^>]+)>Last »</a>', pager)
    if last == 'class="aspNetDisabled"':
        return False
    if last.startswith('href="javascript:__doPostBack('):
        return True
    raise ValueError("Unknown NZRAB paging control")


def architect(row):
    cells = re.findall(r"<td>(.*?)</td>", row, re.S)
    if len(cells) != 4:
        raise ValueError("Incomplete architect record")
    links = [field(r'<a href="(/Search/ArchitectDetail\.aspx\?r=[0-9]+)">([^<]*)</a>', c) for c in cells]
    number, first, last, status = (display(text) for path, text in links)
    path = "/Search/ArchitectDetail.aspx?r=" + number
    if any(link != path for link, _ in links):
        raise ValueError("Inconsistent architect record links")
    return dict(number=number, first_name=first, last_name=last, status=status, url=ROOT + path)


def search(body, term, skipped=None):
    echo = field(r'<input [^>]*\$tbArchiSearch" type="text" value="([^"]*)"', body)
    if html.unescape(echo) != term:
        raise ValueError("NZRAB did not apply this query")
    # NZRAB echoes the term in both text inputs and the form action.
    # Ignore those attributes, but keep visible outage messages.
    body = re.sub(r"<(?:input|form)\b[^>]*>", "", body, flags=re.I)
    if "No results. Please refine your search." in body:
        if "\ufffd" in body:
            raise ValueError("Corrupt NZRAB page")
        # Site navigation is present even on an empty search. Only the results
        # section should contain the board's no-results heading and nothing else.
        section = field(r'<section id="search-results"[^>]*>(.*?)</section>', body)
        if (not re.fullmatch(r'\s*<div id="ContentPlaceHolderBody_ContentPlaceHolderBody_dSearchResults">\s*'
                             r'<h3 id="ContentPlaceHolderBody_ContentPlaceHolderBody_hNoResults"[^>]*>'
                             r'No results\. Please refine your search\.</h3>\s*</div>\s*', section)
                or re.search(r"<(?:tr|td|table)\b|SearchLv_DataPager|ArchitectDetail\.aspx|Reg No\.|Registration number:",
                             body, re.I)):
            raise ValueError("Contradictory register response")
        if re.search(r"\b(?:unavailable|maintenance|unable to load|access denied|try again later|load more)\b"
                     r"""|(?:rel|aria-label)\s*=\s*['"]?next\b|<a\b[^>]*>\s*next\b""", body, re.I):
            raise ValueError("Unavailable or paginated results")
        return [], False
    headers = re.findall(r"<th>(.*?)</th>", body, re.S)
    if headers != ["Reg No.", "First Name", "Last Name", "Reg Status"]:
        raise ValueError("NZRAB register columns changed")
    table = field(r"<tbody>(.*?)</tbody>", body)
    records = re.findall(r"<tr\b([^>]*)>(.*?)</tr>", table, re.S)
    count = len(records)
    more = has_more(body, "top")
    if (has_more(body, "1") != more or not 1 <= count <= 25 or (more and count != 25)
            or count != len(re.findall(r"<tr\b", table)) or table.count("</tr>") != count):
        raise ValueError("Incomplete or inconsistent NZRAB results")
    rows = []
    for index, (attrs, record) in enumerate(records, 1):
        try:
            if attrs:
                raise ValueError("Unknown register row format")
            rows.append(architect(record))
        except ValueError:
            numbers = set(re.findall(r'ArchitectDetail\.aspx\?r=([0-9]+)', record))
            if skipped is not None:
                skipped.append("NZRAB " + numbers.pop() if len(numbers) == 1 else f"row #{index}")
    if not rows or len({r["number"] for r in rows}) != len(rows):
        raise ValueError("Missing or duplicate NZRAB records")
    return rows, more


def initial_registration(row):
    body = fetch(row["url"])
    if "\ufffd" in body:
        raise ValueError("Corrupt NZRAB detail page")
    number = field(r"<p>Registration number: ([0-9]+)</p>", body)
    status = display(field(r"<p>Current status: ([^<]+)</p>", body))
    if number != row["number"] or status != row["status"]:
        raise ValueError("NZRAB detail and search disagree")
    initial = field(r"<p>Initial registration: ([^<]+)</p>", body)
    datetime.strptime(initial, "%Y" if len(initial) == 4 else "%d-%b-%Y")
    return initial


def run(argv):
    meta = provenance(SEARCH, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="Architect name fragment or exact NZRAB number")
    parser.add_argument("--json", action="store_true")
    try:
        term = parser.parse_args(argv).query.strip()
        by_number = bool(re.fullmatch(r"[0-9]+", term))
        if not term.isprintable() or not (by_number or any(c.isalpha() for c in term)):
            raise InputError("Enter an architect name or registration number")
        skipped = []
        terms = [term]
        if not by_number:
            alternate = alternate_name(term)
            if alternate != term and plain(alternate) == plain(term):
                terms.append(alternate)
        for spelling in terms:
            url = SEARCH + "?" + urlencode({"ss": spelling})
            meta["source_url"] = url
            rows, more = search(fetch(url), spelling, skipped)
            if rows:
                break
        if by_number and rows:
            if skipped:
                raise ValueError("Incomplete registration number search")
            if len(rows) != 1 or more or rows[0]["number"] != term:
                raise InputError("No unique exact registration number match. Registration unknown.")
            rows[0]["initial_registration"] = initial_registration(rows[0])
        meta = provenance(url, OWNER)
        meta.update(returned=len(rows), total=None if more else len(rows) + len(skipped), paging_complete=not more,
                    data_date="unknown", notice="Partial first page. Refine the name." if more else "Single page.")
        if not rows:
            meta["notice"] = "No architects listed for this search. Registration unknown."
        if spelling != term:
            meta.update(original_query=term, searched_as=spelling)
            meta["notice"] += f" Also searched as {spelling} after an empty exact search."
        if skipped:
            meta.update(skipped=skipped, skipped_count=len(skipped))
        if not by_number:
            # NZRAB can return a page of partial matches for a full name.
            for row in rows:
                name = plain(row["first_name"] + " " + row["last_name"])
                row["all_name_parts"] = all(part in name for part in plain(term).split())
            if any(not row["all_name_parts"] for row in rows):
                meta["notice"] += " Some displayed names lack parts of the query."
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{OWNER} | update date unknown | retrieved {info['retrieved_at']}")
        print(info["source_url"])
        print(f"{info['returned']} of {info['total'] if info['total'] is not None else 'unknown'} | {info['notice']}")
        if info.get("skipped"):
            print(f"Skipped {info['skipped_count']} records:", ", ".join(info["skipped"]), file=sys.stderr)
        for row in data["results"]:
            suffix = " | Partial name match" if row.get("all_name_parts") is False else ""
            print(f"{row['number']} | {row['first_name']} {row['last_name']} | {row['status']}{suffix}")
            if "initial_registration" in row:
                print("  Initial registration", row["initial_registration"])
            print(" ", row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
