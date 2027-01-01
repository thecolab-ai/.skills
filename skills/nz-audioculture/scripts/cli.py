#!/usr/bin/env python3
"""Find AudioCulture index links and credits on historical artist profiles."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

ROOT = "https://audioculture.co.nz"
INDEX = ROOT + "/music_index"
OWNER = "AudioCulture (Digital Media Trust)"
TERMS = "Personal, educational, non-commercial use only. Credit AudioCulture."
TYPES = {"Person": "profile", "Article": "articles", "Label": "labels", "Collection": "collections"}

NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)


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


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment)).split())


def index(page, query, kind):
    letters = re.findall(r"id='jump-(.)'", page)
    # Bound each link by the next opening tag so a damaged closing tag
    # cannot swallow the following entry.
    links = re.split(r'(?=<a\b[^>]*(?:skippy-col-link|data-klass=))', page)[1:]
    if ("".join(letters) != "#ABCDEFGHIJKLMNOPQRSTUVWXYZ" or not links
            or len(links) < page.count("skippy-col-link")):
        raise ValueError("Missing or changed music index")
    entries, skipped = {}, []
    for pos, link in enumerate(links, 1):
        match = re.match(r'<a class="skippy-col-link" data-name="([^"]*)" data-slug="([^"]*)" '
                         r'data-klass="([^"]*)" href="([^"]*)">([^<]*)</a>', link)
        if not match:
            hint = re.search(r'data-(?:name|slug)="([^"]+)"', link.split(">", 1)[0])
            skipped.append(dict(position=pos, name=html.unescape(hint[1]) if hint else None,
                                reason="Changed index link"))
            continue
        name, slug, klass, path, caption = map(html.unescape, match.groups())
        if (not plain(name) or name != caption or not re.fullmatch(r"[\w&-]+", slug)
                or klass not in TYPES or unquote(path) != f"/{TYPES[klass]}/{slug}"):
            skipped.append(dict(position=pos, name=name or caption or slug, reason="Inconsistent index link"))
            continue
        row = entries.setdefault(path, dict(kind=TYPES[klass], names=[], slug=slug, url=ROOT + path))
        if name not in row["names"]:
            row["names"].append(name)
    if not entries or any(f'data-klass="{klass}"' not in page for klass in TYPES):
        raise ValueError("Missing index category")
    rows = [r for r in entries.values() if (not kind or kind == r["kind"])
            and any(query in plain(n) for n in r["names"])]
    meta = provenance(INDEX, OWNER, licence=TERMS)
    meta.update(source_date="Unknown. Index has no update date.", paging_complete=True,
                index_links=len(links), unique_pages=len(entries), returned=len(rows),
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
    if not rows:
        if skipped:
            return error_envelope(6, "No verified match in incomplete index", meta)
        raise InputError("No matching index name. Try a shorter phrase or another spelling.")
    return result_envelope(rows, meta)


def one(pattern, page):
    values = re.findall(pattern, page, re.S)
    if len(values) != 1:
        raise ValueError("Missing or repeated profile field")
    return values[0]


def profile(page, url):
    if one(r"<meta property='og:url' content='([^']+)'>", page) != url:
        raise ValueError("Profile identity mismatch")
    heading = one(r"<div class='skippy-content-item'>\s*<h1[^>]*>(.*?)</div>", page)
    name = clean(one(r"^(.*?)</h1>", heading))
    aliases = [clean(a) for a in re.findall(r"<h3>(.*?)</h3>", heading, re.S)]
    author, dates = one(r"<div class='author-date'>\s*<div class='author'>(.*?)</div>\s*"
                        r"<div class='date'>(.*?)</div>", page)
    stamp = clean(dates).removeprefix("Published: ").split(" Updated: ")
    parsed = [datetime.strptime(s, "%d %b %Y").date() for s in stamp]
    if (not name or len(parsed) > 2 or parsed[0] > parsed[-1] or parsed[-1] > datetime.now(NZ).date()
            or len(aliases) > 1):
        raise ValueError("Inconsistent profile name or dates")
    row = dict(name=name, alias_label=aliases[0] if aliases else None, members=None, labels=None,
               profile_by=clean(author) or None, published=parsed[0].isoformat(),
               updated=parsed[-1].isoformat() if len(parsed) == 2 else None, url=url)
    skipped = []
    row["credit_links"] = []
    for key in ("members", "labels"):
        marker = f"<div class='box-styles factbox masonry-item span3 {key}'>"
        if marker not in page:
            continue
        block = one(re.escape(marker) + r"\s*<div class='header'>\s*" + key.title() + r":\s*</div>(.*?)</div>", page)
        items = []
        section = "profile" if key == "members" else "labels"
        for pos, part in enumerate(re.split(r"(?=<p\b)", block)[1:], 1):
            credit = re.match(r"<p class='body fact'>(.*?)</p>", part, re.S)
            item = clean(credit[1]) if credit else ""
            if not plain(item):
                skipped.append(dict(box=key, position=pos, name=clean(part) or None,
                                    reason="Missing or changed credit"))
                continue
            items.append(item)
            # Preserve only links printed in this credit, and never fetch them.
            for _, href in re.findall(r"""<a\b[^>]*\shref\s*=\s*(["'])(.*?)\1""", credit[1], re.I):
                if href.startswith("/"):
                    href = ROOT + href
                if re.fullmatch(re.escape(ROOT) + rf"/{section}/[\w-]+", href):
                    row["credit_links"].append(dict(box=key, credit=item, url=href))
        if not items:
            raise ValueError("Incomplete credit box")
        row[key] = items
    meta = provenance(url, OWNER, latest_data=parsed[-1].isoformat(), licence=TERMS)
    meta.update(returned=1, paging_complete=True, partial=bool(skipped),
                skipped_count=len(skipped), skipped=skipped,
                notice="Historical profile credits only. Missing boxes are unknown. Current lineup and label unknown.")
    return result_envelope([row], meta)


def lookup(args):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    search = sub.add_parser("search")
    search.add_argument("query")
    search.add_argument("--kind", choices=TYPES.values())
    show = sub.add_parser("profile")
    show.add_argument("slug")
    for p in (search, show):
        p.add_argument("--json", action="store_true")
    url = INDEX
    try:
        opts = parser.parse_args(args)
        if opts.command == "profile":
            if not re.fullmatch(r"[a-zA-Z0-9-]+", opts.slug):
                raise InputError("Use the profile slug returned by search")
            url = ROOT + "/profile/" + opts.slug
        elif not plain(opts.query):
            raise InputError("Enter a name or phrase")
        data, _, final = nzfetch.fetch_bytes(url, timeout=16, max_bytes=1_500_000,
                                              allowed_hosts={"audioculture.co.nz"}, expect_json=False)
        page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", data.decode("utf-8"), flags=re.I | re.S)
        if (final != url or "</html>" not in page or "class='container footer'" not in page
                or NEXT_LINK.search(page) or re.search(r'<a\b[^>]*\bhref\s*=[^>]*(?:[?&]|&amp;)page=\d', page, re.I)):
            raise ValueError("Page missing, moved or paged")
        if opts.command == "profile":
            return profile(page, url)
        return index(page, plain(opts.query), opts.kind)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        if opts.command == "profile" and exc.status == 404 and not exc.limited:
            return error_envelope(2, "Profile not found. Check the slug in the music index.", provenance(url, OWNER))
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply) and not exc.limited:
            code = 6
        return error_envelope(code, f"AudioCulture request failed: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Invalid AudioCulture page: {exc}", provenance(url, OWNER))


def main(args):
    data = lookup(args)
    meta = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
        if meta.get("partial"):
            print("Skipped", meta["skipped_count"], *meta["skipped"], file=sys.stderr)
    else:
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}\n{TERMS}")
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        if "unique_pages" in meta:
            print(f"{meta['returned']} of {meta['unique_pages']} indexed pages | source date {meta['source_date']}")
            for r in data["results"]:
                print(f"{r['kind']} | {' / '.join(r['names'])} | {r['url']}")
        else:
            row, = data["results"]
            print(f"{row['name']} | by {row['profile_by'] or 'unknown'} | published {row['published']} | "
                  f"updated {row['updated'] or 'unknown'}")
            print(meta["notice"])
            if row["alias_label"]:
                print(row["alias_label"])
            for key in ("members", "labels"):
                print(key.title() + " | " + " / ".join(row[key] or ["unknown"]))
            for link in row["credit_links"]:
                print(link["credit"], link["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
