#!/usr/bin/env python3
"""Find sKids locations and read their published Programme Hours sections."""
import argparse
import html
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.skids.co.nz"
BASE = "https://" + HOST + "/locations/"
OWNER = "sKids"
NOTE = ("Page modification only. Hours may be outdated. Missing services, restrictions, "
        "programme dates, eligibility and vacancies are unknown. Check the linked site.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(text):
    return re.sub(r"\bst\.(?=\s|$)", "st", plain(text))


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=12, max_bytes=1_500_000)
    if final != url:
        raise ValueError("Redirect changed the requested page")
    page = raw.decode("utf-8")
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if ("</html>" not in page or (url != BASE and "\ufffd" in page) or f'<link rel="canonical" href="{url}"' not in page
            or re.search(r"""rel\s*=\s*['"]?next\b|>Load more<""", page, re.I)):
        raise ValueError("Wrong, incomplete or paginated sKids page")
    dates = re.findall(r'article:modified_time" content="([^"]+)"', page)
    if len(dates) != 1:
        raise ValueError("Missing or repeated page modification time")
    stamp = datetime.fromisoformat(dates[0].replace("Z", "+00:00"))
    if not stamp.tzinfo or stamp > datetime.now(timezone.utc):
        raise ValueError("Unknown time zone or future modification time")
    return page, stamp.isoformat()


def locations(page):
    # The Locations dropdown nests regions and sometimes districts above
    # individual sites. Ignore other menus, forms and links in the footer.
    roots = list(re.finditer(r'<a [^>]*href="' + re.escape(BASE) +
                             r'"[^>]*>Locations(?:<i[^>]*></i>)?</a>\s*<ul\b[^>]*>', page))
    if len(roots) != 1:
        raise ValueError("Missing or repeated Locations menu")
    areas, entries = [], []
    menu = page[roots[0].end():]
    for token in re.finditer(r'<a\b([^>]*)>(.*?)</a>(\s*<ul\b[^>]*>)?|</?(?:ul|a)\b[^>]*>',
                             menu, re.S):
        attrs, label, submenu = token.groups()
        if attrs is None:
            if not token[0].startswith("</ul"):
                raise ValueError("Malformed link or unlabelled location menu")
            if not areas:
                break
            areas.pop()
            continue
        if re.search(r"</?(?:a|ul)\b", label):
            raise ValueError("Malformed location menu")
        name = clean(label)
        if submenu:
            if not name or "\ufffd" in name or 'data-type="title"' not in attrs:
                raise ValueError("Unrecognised location grouping")
            areas.append(name)
            continue
        href = re.search(r'\shref="([^"]*)"', attrs)
        url = href[1] if href else ""
        slug = url.removeprefix(BASE).removesuffix("/")
        entries.append(dict(name=name, slug=slug, site_url=url, areas=areas.copy()))
    else:
        raise ValueError("Unclosed Locations menu")

    if re.search(r'href="' + re.escape(BASE) + r'[^"]', menu[token.end():]):
        raise ValueError("Incomplete location menu")
    counts = Counter(r["slug"] for r in entries)
    sites, skipped = {}, []
    for pos, entry in enumerate(entries, 1):
        slug = entry["slug"]
        if (not re.fullmatch("[a-z0-9-]+", slug) or entry["site_url"] != BASE + slug + "/"
                or not fold(entry["name"]) or "\ufffd" in entry["name"] or counts[slug] != 1):
            fallback = slug if re.fullmatch("[a-z0-9-]+", slug) else f"Entry {pos}"
            skipped.append(dict(position=pos, name=entry["name"] or fallback,
                                reason="Missing, invalid or duplicate location link or name"))
        else:
            sites[slug] = entry
    if not sites:
        raise ValueError("No verifiable location links")
    return sites, skipped


def hours(page):
    titles = re.findall(r"<h1[^>]*>(.*?)</h1>", page, re.S)
    # Keep every paragraph, including conditions following the times.
    sections = re.findall(
        r'<h3[^>]*>\s*<span>Programme Hours</span>\s*</h3></div><div class="clear"></div></div>'
        r'<div class="uncode_text_column"\s*>(.*?)</div>\s*(?:</div>\s*)+<div class="vc_row ', page, re.S | re.I)
    if len(titles) != 1 or not clean(titles[0]) or len(sections) != 1:
        raise ValueError("Missing or changed Programme Hours section")
    block = sections[0]
    if (re.search(r"<(?:div|script|style|img|table)\b", block, re.I)
            or not re.search(r"\d\s*(?:am|pm)\b", clean(block), re.I)
            or not re.search(r"school|holiday", clean(block), re.I)):
        raise ValueError("Unrecognised or incomplete programme hours")
    lines = [clean(s) for s in re.split(r"<br\s*/?>|</p>", block, flags=re.I) if clean(s)]
    return dict(page_title=clean(titles[0]), programme_hours=lines)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--search", help="location name or slug substring, or words in a menu area")
    mode.add_argument("--site", help="slug or unique location name from --search")
    parser.add_argument("--json", action="store_true")
    url = BASE
    skipped = []
    try:
        args = parser.parse_args(argv)
        term = fold((args.search if args.search is not None else args.site).strip())
        if not term:
            raise Invalid("Supply a location")
        index, stamp = fetch(BASE)
        sites, skipped = locations(index)
        if args.site is not None:
            matches = [r for s, r in sites.items() if term in (fold(s), fold(r["name"]))]
            skipped_match = any(term == fold(r["name"]) for r in skipped)
            if args.site in sites:
                site = sites[args.site]
            elif len(matches) > 1 or (matches and skipped_match):
                raise Invalid("Ambiguous sKids location. Use the exact slug from --search.")
            elif matches:
                site = matches[0]
            elif skipped_match:
                raise ValueError("Matching menu entry lacks a unique, usable location link")
            else:
                raise Invalid("Unknown sKids location. Use --search to find the listed slug.")
            url = site["site_url"]
            page, stamp = fetch(url)
            rows = [dict(site, **hours(page))]
        else:
            rows = [r for s, r in sites.items()
                    if term in fold(s) or term in fold(r["name"])
                    or any(f" {term} " in f" {fold(area)} " for area in r["areas"])]
            if not rows:
                if any(term in fold(r["name"]) for r in skipped):
                    raise ValueError("Matching menu entry lacks a unique, usable location link")
                raise Invalid("No matching sKids menu entry")
        meta = provenance(url, OWNER, latest_data=stamp)
        meta.update(directory=BASE, listed=len(sites), matches=len(rows), paging_complete=True,
                    partial=True, hours_effective_date=None, timezone="Pacific/Auckland", warning=NOTE)
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        msg = ("network error: " if code in (4, 5) else "") + str(exc)
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    result["meta"].update(skipped_count=len(skipped), skipped=skipped)
    if skipped and "--json" not in argv:
        print("Skipped", len(skipped), "menu entries:", ", ".join(r["name"] for r in skipped), file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {url} | page modified {stamp} | retrieved {meta['retrieved_at']}")
        print(f"{len(rows)} of {len(sites)} menu links | one directory page | Pacific/Auckland | {meta['warning']}")
        for r in rows:
            print(r["name"], r["slug"], " / ".join(r["areas"]), r["site_url"], sep=" | ")
            if "programme_hours" in r:
                print(r["page_title"], *r["programme_hours"], sep="\n")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
