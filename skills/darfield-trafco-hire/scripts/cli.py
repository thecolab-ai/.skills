#!/usr/bin/env python3
"""Read Trafco Hire Centre's NZD guide rates for Darfield, Canterbury."""
import html
import unicodedata
import argparse
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

# A rel attribute can contain several space-separated link types.
NEXT_PAGE = re.compile(r"""\srel\s*=\s*(?:["'][^"'<>]*\s|["']?)next(?=[\s"'/>])""", re.I)
OWNER = "Trafco Hire Centre Limited"
URL = "https://trafcohire.co.nz/pricing.html"
NOTE = ("NZD guide only. Rate date, GST treatment, hours per hire period and availability "
        "unknown. Confirm with Trafco. Blank rates are unlisted.")
EQUIPMENT = ["Product", "Min", "Half Day", "Full Day", "Notes"]
SPECIAL = {"scaffold": ["Hire period", "Price"], "landscape": ["Product", "Price"]}
AMOUNT = r"\$[0-9]+(?:\.[0-9]{1,2})?"


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"trafcohire.co.nz"}, timeout=15, max_bytes=500_000)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def search_text(text):
    text = re.sub(r"(?<=\d)\s*[x×]\s*(?=\d)", "x", plain(text))
    text = re.sub(r"(?<=\d)\s*(?:tonnes?|tons?|t)\b", " ton", text)
    text = re.sub(r"\bdiggers?\b", "excavator", text)
    text = re.sub(r"\bchainsaws?\b", "chain saw", text)
    text = re.sub(r"\bscaffolding\b", "scaffold", text)
    return re.sub(r"\b(?:week|month)\b", lambda m: m[0] + "ly", text)


def matches(row, query):
    labels = search_text(row["category"] + " " + row["item"])
    notes = search_text(row["rates"].get("Notes"))
    # Keep an explicit weight together. Neither 2 nor 5 tonnes matches 2.5.
    for weight in re.findall(r"(?<![\d.])\d+(?:\.\d+)? ton\b", query):
        if not re.search(r"(?<![\d.])" + re.escape(weight) + r"\b", labels + " " + notes):
            return False
    # Notes can be the only published rate. Match complete words there so
    # a request for a week doesn't pick up a weekend-only rate.
    note_words = notes.split()
    return all(word in labels or word in note_words for word in query.split())


def clean(text):
    return " ".join(unescape(text).split())


def cells(row, tag):
    pattern = rf"<{tag}>([^<>]*)</{tag}>"
    if re.sub(pattern, "", row).strip():
        raise ValueError(f"unrecognised {tag} markup")
    return [clean(x) for x in re.findall(pattern, row)]


def read_row(slug, category, raw, headers):
    fields = cells(raw, "td")
    if len(fields) != len(headers) or not fields[0] or "\ufffd" in raw:
        raise ValueError("invalid cells")
    if headers == EQUIPMENT:
        if any(s and not re.fullmatch(AMOUNT, s) for s in fields[1:4]):
            raise ValueError("unexpected hire rate")
        if not any(fields[1:4]) and not re.search(AMOUNT, fields[4]):
            raise ValueError("no rate or priced note")
    elif not re.fullmatch(AMOUNT + r"(?: / [^$·]+(?: · " + AMOUNT + r" / [^$·]+)?)?", fields[1]):
        raise ValueError("unexpected price")
    return dict(category=category, label=headers[0], item=fields[0],
                rates={k: v or None for k, v in zip(headers[1:], fields[1:])},
                url=f"{URL}#pc-{slug}")


def parse(page):
    if (f'<link rel="canonical" href="{URL}">' not in page
            or "All prices in NZD and shown as a guide." not in page
            or not page.rstrip().endswith("</html>")
            or NEXT_PAGE.search(page)
            or re.search(r'[?&]page=|\b(?:expired|superseded|valid until)\b', page, re.I)):
        raise ValueError("unverified, dated, paginated or incomplete price list")
    nav = re.findall(r'<a href="#pc-([a-z0-9-]+)">([^<>]+)</a>', page)
    parts = page.split('<div id="pc-')[1:]
    if (not nav or len(set(k for k, _ in nav)) != len(nav)
            or len(parts) != len(nav) or len(nav) != len(re.findall(r"<table\b", page))):
        raise ValueError("price tables disagree with category index")
    rows, skipped = [], []
    for (slug, heading), part in zip(nav, parts):
        category = clean(heading)
        title = re.match(r'([a-z0-9-]+)">\s*<h3>([^<>]+)</h3>', part)
        table = re.search(r'<table>\s*<thead>\s*<tr>(.*?)</tr>\s*</thead>\s*'
                          r'<tbody>(.*?)</tbody>\s*</table>', part, re.S)
        if not title or title[1] != slug or clean(title[2]) != category or not table:
            raise ValueError(f"missing or changed table for {category}")
        headers = cells(table[1], "th")
        if headers != SPECIAL.get(slug, EQUIPMENT):
            raise ValueError(f"changed columns in {category}")
        body = table[2]
        row_pattern = r"<tr\b[^>]*>(.*?)</tr>"
        raw_rows = re.findall(row_pattern, body, re.S)
        if not raw_rows or re.sub(row_pattern, "", body, flags=re.S).strip():
            raise ValueError(f"empty or incomplete rows in {category}")
        for i, raw in enumerate(raw_rows, 1):
            try:
                rows.append(read_row(slug, category, raw, headers))
            except ValueError as exc:
                name = re.match(r"\s*<td>([^<>]+)</td>", raw)
                item = clean(name[1]) if name else "unknown item"
                skipped.append(f"{category} row {i} ({item}): {exc}")
    if not rows:
        raise ValueError("no readable prices")
    return rows, skipped, len(nav)


def shop_hours(page):
    match = re.search(r"<h4\b[^>]*>Hours</h4>\s*<div\b[^>]*>(.*?)</div>", page, re.S)
    if match:
        hours = [clean(span) for span in re.findall(r"<span>([^<>]+)</span>", match[1])]
        if len(hours) == 3 and all(line.startswith(day) and "·" in line and "\ufffd" not in line
                                   for line, day in zip(hours, ("Mon", "Sat", "Sun"))):
            return hours
    return None


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--query", help="match words in item, category and notes")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.query is not None and not any(c.isalnum() for c in args.query):
            raise Invalid("Enter item or category words")
        query = search_text(args.query)
        page = fetch_text(URL)
        rows, skipped, groups = parse(page)
        results = [r for r in rows if matches(r, query)]
        if not results:
            if skipped:
                raise ValueError("no verified match in partial list. " + "; ".join(skipped[:3]))
            raise Invalid("No matching item, category or note in this price list")
        meta = provenance(URL, OWNER)
        meta.update(shop_hours=shop_hours(page), currency="NZD", effective_date=None, warning=NOTE, categories=groups,
                    source_rows=len(rows) + len(skipped), returned=len(results), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.UnexpectedReply:
        return error_envelope(6, "Unexpected price list response", provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Trafco data: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
        print(NOTE)
        if meta["shop_hours"]:
            print("Shop hours", *meta["shop_hours"], sep=" | ")
        print(f"{meta['returned']} of {meta['source_rows']} entries across {meta['categories']} tables, one page")
        if meta["partial"]:
            print("Partial results. Skipped", meta["skipped_count"], *meta["skipped"], sep="\n")
        for r in data["results"]:
            print(r["category"], r["item"], *(f"{k} {v}" for k, v in r["rates"].items() if v), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
