#!/usr/bin/env python3
"""Read Hamilton City Libraries' event cards for a published calendar filter."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

HOST = "hamiltonlibraries.co.nz"
BASE = "https://hamiltonlibraries.co.nz"
URL = BASE + "/all-events/whats-on"
OWNER = "Hamilton City Libraries"
PERIODS = ("this-week", "next-week", "this-month", "next-month")


class Invalid(ValueError):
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
    text = " ".join(html.unescape(text).split())
    if not text or "\ufffd" in text:
        raise ValueError("Unreadable event field")
    return text


def fold_double_vowels(value):
    # The library uses Waikato double vowels in these words.
    return re.sub(r"\b(?:whaanau|maaori)\b", lambda m: m[0].replace("aa", "a"), value)


def matches(row, term):
    variant = fold_double_vowels(term)
    for value in (row["title"], row["location"], *row["tags"], *row["labels"], row["description"]):
        field = plain(value)
        if term in field or variant in fold_double_vowels(field):
            return True
    return False


def description(body):
    paragraphs = re.findall(r'<p class="line-clamp-3">(.*?)</p>', body, re.S)
    if not paragraphs:
        return None
    summary, = paragraphs
    summary = re.sub(r"</?(?:b|strong|em|i)>", "", summary)
    if "<" in summary:
        raise ValueError("Unrecognised description markup")
    return clean(summary) if html.unescape(summary).strip() else None


def cards(markup):
    rows = []
    anchor = re.compile(r'<a\b([^>]*)>(.*?)</a>', re.S)
    if anchor.sub("", markup).strip():
        raise ValueError("Unexpected content outside event cards")
    for attrs, body in anchor.findall(markup):
        link = re.search(r'\shref="(/(?!/)[-a-zA-Z0-9_/]+)"', attrs)
        url = BASE + link[1] if link else None
        title = None
        try:
            heading, = re.findall(r'<h2[^>]*>([^<>]+)</h2>', body)
            title = clean(heading)
            places = re.findall(r'<p class="h6">([^<>]+)</p>', body)
            place = html.unescape(places[0]).strip() if len(places) == 1 else ""
            badges, tags = [], []
            for style, label in re.findall(r'<span class="([^"]+)">([^<>]+)</span>', body.split("<h2")[0]):
                if "bg-black" in style.split():
                    tags.append(clean(label))
                elif "bg-hcl-" in style:
                    badges.append(clean(label))
                else:
                    raise ValueError("Unknown event label")
            if not tags or not url:
                raise ValueError("Missing tags or invalid event path")
            row = dict(title=title, location=clean(places[0]) if place and "\ufffd" not in place else None,
                       labels=badges, tags=tags, description=None, url=url)
            try:
                row["description"] = description(body)
            except ValueError:
                row["bad_description"] = True
            rows.append(row)
        except ValueError:
            rows.append(dict(title=title, url=url, skipped=True))
    if len(rows) != len(re.findall(r"<a\b", markup)):
        raise ValueError("Unexpected event card")
    return rows


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=500000,
                                         accept="application/json,*/*", expect_json=True)
    actual, expected = urlsplit(final), urlsplit(url)
    if (actual.scheme != "https" or actual.hostname != HOST
            or actual.path.removesuffix("/") != expected.path
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(expected.query)):
        raise ValueError("Redirect changed the calendar or its filters")
    return json.loads(body.decode("utf-8"))


def listings(period):
    rows, sources = [], []
    total = None
    today = nztime.now().date()
    for _ in range(10):
        source = f"{URL}/loadmore?when={period}&offset={len(rows)}"
        page = fetch_page(source)
        sources.append(source)
        if (not isinstance(page, dict) or set(page) != {"html", "hasMore", "totalResults", "nextOffset"}
                or not isinstance(page["html"], str) or type(page["hasMore"]) is not bool
                or any(type(page[k]) is not int for k in ("nextOffset", "totalResults"))):
            raise ValueError("Invalid calendar pagination")
        if total is None:
            total = page["totalResults"]
        if (total == page["totalResults"] == 0 and not rows and page["nextOffset"] == 0
                and not page["hasMore"] and not page["html"].strip()):
            if nztime.now().date() != today:
                raise ValueError("Calendar day changed")
            return rows, sources, today
        batch = cards(page["html"])
        rows.extend(batch)
        urls = [r["url"] for r in rows if r["url"]]
        if (not batch or total != page["totalResults"] or len(rows) != page["nextOffset"]
                or total < len(rows) or page["hasMore"] != (total > len(rows))
                or len(set(urls)) != len(urls) or nztime.now().date() != today):
            raise ValueError("Empty, inconsistent or changing calendar. Retry or check the site")
        if not page["hasMore"]:
            return rows, sources, today
    raise ValueError("Incomplete calendar after ten pages")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("period", choices=PERIODS)
    parser.add_argument("--query", help="Substring of a title, branch, tag, badge or description")
    parser.add_argument("--json", action="store_true")
    url, retry = URL, None
    try:
        args = parser.parse_args(argv)
        url += "?when=" + args.period
        term = plain(args.query)
        if args.query is not None and not term:
            raise Invalid("Enter a title, branch or tag")
        rows, sources, today = listings(args.period)
        valid = [r for r in rows if not r.get("skipped")]
        warnings = [f"Skipped unreadable card {i}: {r['title'] or r['url'] or 'unnamed'}"
                    for i, r in enumerate(rows, 1) if r.get("skipped")]
        warnings.extend(f"{r['title']}: location unknown" for r in valid if not r["location"])
        warnings.extend(f"{r['title']}: unreadable description" for r in valid if r.pop("bad_description", False))
        selected = [r for r in valid if matches(r, term)]
        if rows and not selected:
            if warnings:
                raise ValueError("No verified match. " + " ".join(warnings))
            raise Invalid(f"No matching card in {len(valid)} readable listings. Branch details may be incomplete.")
        meta = provenance(url, OWNER, licence="Copyright Hamilton City Libraries")
        meta.update(period=args.period, as_of_nz=today.isoformat(), source_pages=sources, total=len(rows),
                    returned=len(selected), paging_complete=True,
                    warning="Undated calendar snapshot. Cards may span months or include past dates. "
                            "Check each link for sessions, branch exceptions, closures and bookings.")
        if not rows:
            meta["warning"] = "No events listed for this period. " + meta["warning"]
        result = result_envelope(selected, meta)
        if warnings:
            result["warnings"] = warnings
            meta.update(partial=True, skipped=len(rows) - len(valid))
        return result
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify Hamilton calendar: {exc}"
    return error_envelope(code, message, provenance(url, OWNER), retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("{period} | NZ date {as_of_nz} | {returned} of {total} listings".format(**meta))
        print(meta["warning"])
        for warning in data.get("warnings", []):
            print(warning)
        for row in data["results"]:
            print(row["title"], row["location"] or "Location unknown", ", ".join(row["labels"] + row["tags"]), row["url"], sep=" — ")
            if row["description"]:
                print("  " + row["description"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
