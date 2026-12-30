#!/usr/bin/env python3
"""Read Melbourne State Library hours, holiday notices and space closures."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

# rel can contain several space-separated link types.
NEXT_PAGE = re.compile(r"""(?<![\w-])rel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>]|$)""", re.I)

HOST = "www.slv.vic.gov.au"
URL = f"https://{HOST}/visit/opening-hours"
OWNER = "State Library Victoria"
LICENCE = "© State Library Victoria. Restricted use. See https://www.slv.vic.gov.au/copyright"
NOTE = ("Published hours and static notices only. Melbourne time (AEST/AEDT). "
        "Update date and years of undated notices unknown. Live opening and other closures unknown.")
REQUIRED = {"Library opening hours", "Cafe and bookshop opening hours", "Exhibitions",
            "Heritage Collections Reading Room"}
TIME = r"(?:0?[1-9]|1[0-2])(?:[.:][0-5]\d)?\s*[ap]m\b"
MAIN_RANGE = re.compile(
    r"(?:(?:the )?(?:state )?library(?: victoria)?(?: is)? )?"
    r"(?:open )?(?:(?:daily|every day|monday to sunday)[:,]? )?(?:from )?"
    rf"{TIME}\s*(?:to|until|[-–—])\s*{TIME}", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=500_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(value):
    value = re.sub(r"<br\s*/?>", " ", value, flags=re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def parse(page):
    if "</html>" not in page or "\ufffd" in page or NEXT_PAGE.search(page):
        raise ValueError("Incomplete opening hours page")
    article, = re.findall(r"<article>(.*?)</article>", page, re.S)
    if (not re.search(r"<h1[^>]*>Opening hours</h1>", article)
            or re.search(r"<(?:script|style|table|iframe)\b", article)):
        raise ValueError("Unexpected hours article")
    banners = re.findall(r'<section id="block-announcement-bar-[^"]*"[^>]*>(.*?)</section>', page, re.S)
    if page.count('id="block-announcement-bar-') != len(banners):
        raise ValueError("Incomplete announcement")
    notices = []
    for banner in banners:
        inner, = re.findall(r'<div class="announcement-bar-inner">(.*?)</div>', banner, re.S)
        notice = text(inner)
        if not notice:
            raise ValueError("Empty notice")
        notices.append(notice)
    groups = re.split(r"<h2>(.*?)</h2>", article, flags=re.S)
    if article.count("<h2") != len(groups) // 2:
        raise ValueError("Changed section headings")
    rows, skipped = [], []
    seen = set()
    for title, body in zip(groups[1::2], groups[2::2]):
        title = text(title)
        key = plain(title)
        if not key or key in seen:
            raise ValueError("Missing or repeated opening hours heading")
        seen.add(key)
        pattern = r"<(p|li|h3)>(.*?)</\1>"
        parts = re.findall(pattern, body, re.S)
        if (len(re.findall(r"<(?:p|li|h3)\b", body)) != len(parts)
                or text(re.sub(pattern, "", body, flags=re.S))
                or re.search(r"</?(?:td|th|tr)\b", body)):
            raise ValueError("Unexpected opening hours layout")
        lines = []
        for index, (_, part) in enumerate(parts, 1):
            line = text(part)
            if line:
                lines.append(line)
            else:
                skipped.append(f"{title} (empty line {index})")
        if lines:
            rows.append(dict(section=title, lines=lines))
        elif not parts:
            skipped.append(f"{title} (empty section)")
    if not {plain(title) for title in REQUIRED}.issubset(seen):
        raise ValueError("Missing library, shop, exhibition or reading room section")
    hours = next((" ".join(r["lines"]) for r in rows if plain(r["section"]) == "library opening hours"), "")
    if not MAIN_RANGE.match(hours) or "holiday" not in plain(hours):
        raise ValueError("Main hours or holiday information missing")
    return notices, rows, skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = fetch_text(URL)
        notices, rows, skipped = parse(page)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        message = ("Network error" if code in (4, 5) else "Hours unknown") + f": {exc}"
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(total_sections=len(rows), paging_complete=True, latest_data=None,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                announcements=notices or None, timezone="Australia/Melbourne", warning=NOTE)
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{OWNER} | {len(rows)} sections | {URL} retrieved {meta['retrieved_at']}")
        print(NOTE)
        if skipped:
            print("Partial hours. Skipped", len(skipped), *skipped)
        for notice in notices:
            print(notice)
        for row in rows:
            print(row["section"])
            for line in row["lines"]:
                print("  " + line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
