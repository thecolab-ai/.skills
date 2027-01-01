#!/usr/bin/env python3
"""Read NZIFF archive search cards and standalone film listings."""
import argparse
from datetime import date
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import quote, unquote, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "New Zealand Film Festival Trust"
BASE = "https://www.nziff.co.nz"
SEARCH = BASE + "/archives/search/"
PREFIX = r"(?:nziff-)?([0-9]{4})/archive(?:-[0-9]+)?/"
ENTRY = PREFIX + r"[a-z0-9-]+"
SHORT = PREFIX + r"short/[a-z0-9-]+/#short-[a-f0-9-]+"
AUTUMN = r"([0-9]{4})-autumn-events/archive(?:-[0-9]+)?/[a-z0-9-]+/"
WARNING = "Incomplete historical archive. No current screenings or availability. Blank fields mean unknown."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(raw):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", raw)).split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def title_words(value):
    return " ".join(plain(value).replace(",", " ").split())


def search(page, query):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    (term, count), = re.findall(r'Searching the festival archive for <em class="query">(.*?)</em> returned (\d+) results?', page)
    if (text(term) != query or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I)
            or re.search(r"""\b(?:class|id)\s*=\s*['"][^'"]*pagination""", page, re.I)):
        raise ValueError("Mismatched or paged archive search")
    cards = re.findall(r'<article class="card film-card js-film-card archive-card"[^>]*>(.*?)</article>', page, re.S)
    if len(cards) != int(count) or len(cards) != page.count('<article class="card film-card'):
        raise ValueError("Search result count mismatch")
    if not cards:
        # The zero-results heading and sitewide suggestion share an outer article.
        article, = re.findall(r'<article class="primary-article search-article"[^>]*>(.*?)</article>', page, re.S)
        if (page.count("<article") != 1 or 'class="results-group repeat-search"' not in article
                or 'returned 0 results</h1>' not in article or article.count('class="results-group') != 1
                or text(article.split("</h1>", 1)[-1]) != "Try a sitewide search instead?"
                or re.search(r"""\bclass\s*=\s*['"][^'"]*film-card""", page, re.I)
                or re.search(r"unavailable|unable to load|maintenance",
                             text(page.replace(f'<em class="query">{term}</em>', "")), re.I)):
            raise ValueError("Contradictory empty archive")
    rows, skipped, seen = [], [], set()
    words = title_words(query)
    for index, card in enumerate(cards, 1):
        try:
            row = parse_card(card, words)
            identity = row["key"] or row["url"]
            if identity in seen:
                raise ValueError("Repeated archive link")
        except ValueError as exc:
            name = re.search(r'<span itemprop="name">(.*?)</span>', card, re.S)
            label = text(name[1]) if name else ""
            skipped.append(f"card {index} {label} ({exc})")
            continue
        seen.add(identity)
        rows.append(row)
    if cards and not rows:
        raise ValueError(f"No readable archive cards. {skipped[0]}")
    return rows, skipped


def parse_card(card, words):
    (path, title), = re.findall(r'<a href="/([^"]+)" itemprop="url"><span itemprop="name">(.*?)</span>', card)
    key = path.rstrip("/")
    entry = re.fullmatch(ENTRY, key)
    short = re.fullmatch(SHORT, path)
    autumn = re.fullmatch(AUTUMN, path)
    if not (entry or short or autumn) or not text(title):
        raise ValueError("Unknown archive entry")
    director = re.search(r'<span itemprop="director">(.*?)</span>', card, re.S)
    alternate = re.search(r'<h4 [^>]*itemprop="alternateTitle">(.*?)</h4>', card, re.S)
    other = text(alternate[1]) if alternate else None
    name = text(title)
    return dict(title=name, festival_year=int((entry or short or autumn)[1]),
                programme="Autumn Events" if autumn else "NZIFF", alternate_title=other,
                title_match=words in title_words(name) or words in title_words(other),
                director_label=text(director[1]) if director else None,
                key=key if entry else None, url=BASE + "/" + path)


def credit_labels(page):
    # A single name span may hold several people or a role in parentheses.
    labels = {}
    for section in re.findall(r'<section class="film-credits[^"]*">(.*?)</section>', page, re.S):
        for block in section.split('<div class="meta-block">')[1:]:
            title = re.search(r'<h4 class="title">([^<]+)</h4>', block)
            names = [text(s) for s in re.findall(r'<span itemprop="name">(.*?)</span>', block, re.S)]
            if title and names and all(names):
                labels.setdefault(text(title[1]), []).extend(names)
    return {role: ", ".join(names) for role, names in labels.items()} or None


def show(page, key):
    page = re.sub(r"<!--.*?(?:-->|\Z)", "", page, flags=re.S)
    url = BASE + "/" + key + "/"
    items = [json.loads(body) for body in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]
    movie, = [v for v in items if isinstance(v, dict) and v.get("@type") == "Movie"]
    if movie["url"] != url or movie["@id"] != url:
        raise ValueError("Mismatched movie link")
    year = re.fullmatch(ENTRY, key)[1]
    if not re.search(r'Screened as part of <a href="/(?:nziff-)?' + year + r'/">(?:NZIFF )?' + year + r'</a>', page):
        raise ValueError("Missing festival year")
    header, = re.findall(r'<header class="article-header js-article-header film-info">(.*?)</header>', page, re.S)
    title, = re.findall(r'<span itemprop="name">(.*?)</span>', header)
    alternate = re.search(r'<h2 class="title-extra">(.*?)</h2>', header, re.S)
    film_year, = re.findall(r'itemprop="copyrightYear">([^<]*)</span>', header)
    if not text(title) or text(title) != text(movie["name"]) or (film_year and not film_year.isdecimal()):
        raise ValueError("Missing or inconsistent film title or year")
    credits = [text(s) for s in re.findall(r'<a [^>]*itemprop="director">(.*?)</a>', header)]
    if not credits or not all(credits):
        raise ValueError("No standalone director credit. Check the original listing.")
    section, = re.findall(r'<section class="screening-meta">(.*?)</section>', page, re.S)
    geo, = re.findall(r'<div class="film-geo">(.*?)</div>', section, re.S)
    (duration, printed), = re.findall(r'<span itemprop="duration" content="PT(\d+)M">(\d+) minutes?</span>', section)
    if printed != duration or not int(duration) or not text(geo):
        raise ValueError("Unexpected duration or geography")
    modified = date.fromisoformat(movie["dateModified"]).isoformat()
    return dict(title=text(title), festival_year=int(year), film_year=int(film_year) if film_year else None,
                alternate_title=text(alternate[1]) if alternate else None, credit_labels=credit_labels(page),
                director_credits=credits, origin_language_label=text(geo), minutes=int(duration), url=url), modified


def fetch_page(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.nziff.co.nz"}, timeout=14, max_bytes=2000000)
    page = raw.decode("utf-8")
    destination = urlsplit(final)
    if (destination.scheme != "https" or destination.netloc.lower() != urlsplit(BASE).netloc
            or destination.query or unquote(destination.path, errors="strict").removesuffix("/")
            != unquote(urlsplit(url).path).removesuffix("/") or "</html>" not in page):
        raise ValueError("Unexpected redirect or incomplete page")
    return page


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    for cmd, arg in (("search", "keywords"), ("show", "key")):
        action = sub.add_parser(cmd, allow_abbrev=False)
        action.add_argument(arg)
        action.add_argument("--json", action="store_true")
    url = SEARCH
    retry = None
    try:
        args = parser.parse_args(argv)
        warning, latest, skipped = WARNING, None, []
        literal_url = None
        if args.command == "search":
            query = " ".join(args.keywords.split())
            if not 1 <= len(query) <= 120 or not any(c.isalnum() for c in query) or "/" in query:
                raise Invalid("Give title keywords without slashes (maximum 120 characters)")
            url += quote(query, safe="") + "/"
            rows, skipped = search(fetch_page(url), query)
            # Hyphens can be significant to the archive, e.g. Jean-Luc.
            if not rows:
                variant = " ".join(re.sub(r"[-\u2010-\u2015\u2212]", " ", query).split())
                variant = variant.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
                if variant != query:
                    literal_url = url
                    url = SEARCH + quote(variant, safe="") + "/"
                    rows, skipped = search(fetch_page(url), variant)
                    warning += f" Literal search returned no cards. Retried with {variant!r}."
            if skipped:
                warning += f" Skipped {len(skipped)}: " + ", ".join(skipped)
            if rows and not any(r["title_match"] for r in rows):
                warning += " No returned title contains the full search phrase."
            if not rows:
                warning += " No archive results listed. Other screenings unknown."
            warning += " Search may include related programmes. Index update date unknown."
        else:
            if len(args.key) > 400 or not re.fullmatch(ENTRY, args.key):
                raise Invalid("Use a standalone listing key returned by search")
            url = BASE + "/" + args.key + "/"
            item, latest = show(fetch_page(url), args.key)
            rows = [item]
        count = len(rows) + len(skipped)
        capped = count >= 100
        if capped:
            warning += " Possibly capped at 100 matches. Narrow the search."
        meta = provenance(url, OWNER, licence="Copyright New Zealand Film Festival Trust", latest_data=latest)
        if literal_url:
            meta["literal_url"] = literal_url
        meta.update(total=None if capped else count, returned=len(rows), paging_complete=not capped,
                    skipped=len(skipped), partial=capped or bool(skipped), warning=warning)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
        if args.command == "show" and exc.status == 404 and not exc.limited:
            code, message = 2, "Listing not found (HTTP 404). Use a standalone key from search."
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify NZIFF archive record: {exc}"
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
        print(meta["returned"], "returned |", meta["warning"])
        for row in data["results"]:
            print(row.get("programme", "NZIFF"), row["festival_year"], row["title"], row["url"])
            if "key" in row:
                print(row["alternate_title"] or "", row["director_label"] or "credit unknown",
                      row["key"] or "link only", "title match" if row["title_match"] else "related result",
                      sep=" | ")
            else:
                if row["alternate_title"]:
                    print("Alternate title", row["alternate_title"])
                for role, label in (row["credit_labels"] or {}).items():
                    if role not in ("Director", "Directors"):
                        print(role, label, sep=" | ")
                print("Film year", row["film_year"] or "unknown", " | ".join(row["director_credits"]),
                      row["origin_language_label"], row["minutes"], "minutes | modified", meta["latest_data"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
