#!/usr/bin/env python3
"""Find headwords in Te Aka or read one entry's numbered definitions."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SITE = "https://maoridictionary.co.nz"
WORD_ID = r"[1-9][0-9]{0,8}"
WORD_LINK = r'href="https://maoridictionary\.co\.nz/word/([0-9]+)" title="Link to this word"'
OWNER = "John C Moorfield, Te Aka Māori Dictionary"
RIGHTS = "Copyright John C Moorfield, Te Aka Māori Dictionary. No open licence identified."
NOTE = ("Entry dates unknown. Search matches may be related terms. Read the dictionary for context, "
        "usage examples, pronunciation and references. Audio playback is unverified.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    text = " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())
    if not text:
        raise ValueError("Empty dictionary field")
    return text


def plain(text):
    """Compare headwords without altering the dictionary spelling or query."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(text))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def single(pattern, section):
    matches = re.findall(pattern, section, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or repeated dictionary field")
    return matches[0]


def entry(block, include_definitions):
    flags, name, heading = single(r'<h2 class="title([^"]*)">([^<]+)(.*?)</h2>', block)
    number = single(WORD_LINK, heading)
    if not re.fullmatch(WORD_ID, number):
        raise ValueError("Invalid entry ID")
    audio = re.findall(r'<audio x-ref="word-audio-(\d+)" src="[^"]+"', heading)
    if (flags.strip() not in ("", "no-audio") or audio != ([] if flags.strip() else [number])
            or len(audio) != heading.count("<audio")):
        raise ValueError("Unrecognised pronunciation metadata")
    parts = re.findall(r'<div class="flex-1 detail">\s*<p class="mb-0"><strong>(\d+)\.</strong>'
                       r'(.*?)(?=<(?:div|p)\b|</p>)', block, re.S)
    if (not parts or len(parts) != block.count('class="flex-1 detail"')
            or len(parts) != block.count('<p class="mb-0"><strong>')
            or any(int(no) != index for index, (no, _) in enumerate(parts, 1))):
        raise ValueError("Incomplete or unfamiliar numbered meanings")
    row = dict(id=number, headword=clean(name), url=f"{SITE}/word/{number}",
               pronunciation_listed=bool(audio), sense_count=len(parts))
    if include_definitions:
        row["senses"] = [dict(number=int(no), text=clean(value)) for no, value in parts]
    return row


def parse(page, query=None, word_id=None, meanings=False):
    if "</html>" not in page:
        raise ValueError("Incomplete Te Aka page")
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    title = clean(single(r"<title>(.*?) - Te Aka Māori Dictionary</title>", page))
    if query is not None and title != query:
        raise ValueError("Keyword mismatch")
    pattern = re.compile(r'<section class="word-def [^"]*"[^>]*>(.*?)</section>', re.S)
    blocks = pattern.findall(page)
    outside = pattern.sub("", page)
    if ("\ufffd" in outside or re.search(r"""<a\b[^>]*\btitle\s*=\s*['"]Link to this word['"]""", outside, re.I)
            or re.search(r"""<[^>]*\bclass\s*=\s*['"][^'"]*\bword-def\b""", outside, re.I)):
        raise ValueError("Incomplete Te Aka page")
    alert = """<h2 class="text-secondary alert">We couldn't find that</h2>"""
    if query and alert in page:
        # A banner outside the result can invalidate an otherwise intact empty response.
        visible = re.sub(r"<title>.*?</title>", "", page, flags=re.S)
        if re.search(r"maintenance|unavailable|unable to load", clean(visible), re.I):
            raise ValueError("Dictionary search unavailable")
        section = single(r'<div class="result">\s*<section class="content-wrapper">(.*?)</section>', page)
        if (blocks or page.count('class="result"') != 1
                or page.count('class="text-secondary alert"') != 1
                or re.search(r"""class=['"]loader|\brel\s*=\s*(?:["'][^"']*\b)?next\b""", page, re.I)
                or re.search(r"""<template\b|\shidden\b|aria-hidden\s*=\s*['"]?true|display\s*:\s*none"""
                             r"""|visibility\s*:\s*hidden""", section, re.I)
                or not re.search(re.escape(alert) + r"\s*<p>Here are some tips to help you find what you are "
                                 r"looking for:</p>", section)):
            raise ValueError("Conflicting dictionary results")
        return [], dict(total=0, paging_complete=True, partial=False, load_more_present=False,
                        warning="No entries listed. Other spellings unknown. " + NOTE)
    if not blocks or len(blocks) != page.count('<section class="word-def') or len(blocks) > 20:
        raise ValueError("Missing or incomplete word list")
    loader = '<section class="loader"' in page or 'rel="next"' in page
    candidates, skipped = [], []
    for pos, block in enumerate(blocks, 1):
        heading = re.search(r'<h2\b[^>]*>([^<]+)', block)
        name = " ".join(html.unescape(heading[1]).split()) if heading else ""
        ref = f"entry {pos}: {name or 'unknown headword'}"
        try:
            if "\ufffd" in html.unescape(block) or block.count('title="Link to this word"') != 1:
                raise ValueError("Incomplete word entry")
            candidates.append((ref, entry(block, word_id is not None or meanings)))
        except ValueError:
            skipped.append(ref)
    # A broken entry may still contain a conflicting link to another result.
    counts = Counter(number for block in blocks for number in re.findall(WORD_LINK, block))
    rows = []
    for ref, row in candidates:
        if counts[row["id"]] > 1:
            skipped.append(ref)
        else:
            rows.append(row)
    if not rows:
        raise ValueError("No verifiable dictionary entries")
    if word_id:
        if len(blocks) != 1 or rows[0]["id"] != word_id or title != rows[0]["headword"] or loader:
            raise ValueError("Wrong or incomplete word page")
        return rows, dict(total=1, paging_complete=True, partial=False, warning=NOTE)
    more = loader or len(blocks) == 20
    scope = "First search page only. " + ("More matches may be available. " if more else "Total unknown. ")
    return rows, dict(total=None, paging_complete=False if more else None, partial=True,
                      skipped_count=len(skipped), skipped=skipped, load_more_present=loader, warning=scope + NOTE)


def read_page(url):
    def identity(value):
        parts = urlsplit(value)
        return (parts.scheme, parts.netloc.lower().removesuffix(":443"), parts.path.removesuffix("/"),
                sorted(parse_qsl(parts.query, keep_blank_values=True)))

    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"maoridictionary.co.nz"}, timeout=15, max_bytes=3_000_000,
        expect_json=False)
    if identity(final) != identity(url):
        raise ValueError("Redirect changed the requested page or query")
    return body.decode("utf-8", errors="replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    search = sub.add_parser("search")
    search.add_argument("keyword", help="Māori or English keyword or phrase")
    search.add_argument("--meanings", action="store_true", help="Include numbered meanings on the search page")
    show = sub.add_parser("word")
    show.add_argument("id", help="Entry ID from search")
    for cmd in (search, show):
        cmd.add_argument("--json", action="store_true")
    url = SITE + "/"
    retry = None
    try:
        args = parser.parse_args(argv)
        query = word_id = None
        if args.action == "search":
            query = unicodedata.normalize("NFC", " ".join(args.keyword.split()))
            if not any(c.isalpha() for c in query) or len(query) > 100:
                raise Invalid("Enter a keyword or phrase of up to 100 characters")
            url += "search?" + urlencode({"keywords": query})
        else:
            word_id = args.id
            if not re.fullmatch(WORD_ID, word_id):
                raise Invalid("Use the numeric entry ID returned by search")
            url += "word/" + word_id
        page = read_page(url)
        meanings = args.action == "search" and args.meanings
        rows, info = parse(page, query, word_id, meanings)
        # Te Aka indexes some proper names with the article after a comma.
        phrase = (query or "").strip("\"'‘’“” ")
        if not rows and phrase.lower().startswith("te ") and "," not in phrase:
            alternate = phrase[3:] + ", Te"
            original = url
            url = SITE + "/search?" + urlencode({"keywords": alternate})
            matches, details = parse(read_page(url), alternate, meanings=meanings)
            if any(plain(r["headword"]) == plain(alternate) for r in matches):
                rows, info = matches, details
                info["original_search_url"] = original
                info["warning"] = f"No direct matches. Searched as {alternate}. " + info["warning"]
            elif details.get("skipped_count"):
                raise ValueError("Incomplete alternative headword search")
            else:
                url = original
        meta = provenance(url, OWNER, licence=RIGHTS)
        meta.update(info, returned=len(rows), entry_date=None)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Could not verify Te Aka data: {exc}"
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
        if "original_search_url" in meta:
            print("Original search", meta["original_search_url"])
        print(meta["returned"], "entries.", meta["warning"])
        if meta.get("skipped_count"):
            print("Skipped", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            print(row["headword"], row["id"], row["sense_count"], "sense(s)",
                  "audio listed" if row["pronunciation_listed"] else "no audio listed", row["url"])
            for sense in row.get("senses", []):
                print("  {number}. {text}".format(**sense))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
