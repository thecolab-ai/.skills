#!/usr/bin/env python3
"""Read Transport Canberra's service notice index or one linked notice."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import page_generated_comment, visible_html

INDEX = "https://www.transport.act.gov.au/news/service-alerts-and-updates"
PREFIX = INDEX + "/service-updates/"
ID = r"[a-z0-9_-]+/[a-z0-9_-]+"
OWNER = "Transport Canberra"
LICENCE = "© ACT Government. Restricted reuse. https://www.transport.act.gov.au/copyright-and-disclaimer"
SCOPE = ("Published notices only. Dates posted or modified may differ from dates affected. "
         "Current service status unknown. Open the source for maps and links.")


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


def one(pattern, text):
    hits = re.findall(pattern, text, re.S)
    if len(hits) != 1:
        raise ValueError("Missing or repeated notice field")
    return hits[0].strip()


def visible_text(text):
    return " ".join(unescape(re.sub(r"<[^>]*>", "", text)).split())


def index_rows(main, generated):
    feed = one(r'<div class="news-feed -service-updates loadnews">(.*)', main)
    cards = re.findall(r"<article>(.*?)</article>", feed, re.S)
    outside = re.sub(r"<article>.*?</article>", "", feed, flags=re.S)
    if not cards and re.fullmatch(r'\s*<div class="news-feed -service-updates loadnews">\s*</div>\s*', main):
        return [], []
    if (not cards or feed.count('class="item ') != len(cards)
            or feed.count("<article") != len(cards) or feed.count("<hr") != len(cards)
            or re.search(r"<h2|<date|</article>", outside)
            or re.search(r"<(?:s|strike|del)\b|line-through", main.replace(feed, outside), re.I)
            or re.search(r'pagination|[?&]page=|load more|>next\b', main, re.I)):
        raise ValueError("Empty, incomplete or paginated service notice list")
    rows, skipped, seen = [], [], set()
    for number, card in enumerate(cards, 1):
        key = f"article {number}"
        try:
            url = one(r'<h2>\s*<a href="([^"]+)"', card)
            if url.startswith(PREFIX) and re.fullmatch(ID, url[len(PREFIX):]):
                key = url[len(PREFIX):]
            title = visible_text(one(r"<a [^>]+>(.*?)</a>", card))
            if not re.fullmatch(ID, key):
                key = title or key
                raise ValueError("Unexpected notice URL")
            if not title or key in seen or card.count("<h2") != 1 or card.count("<date") != 1:
                raise ValueError("Missing or repeated notice data")
            if re.search(r"<(?:s|strike|del)\b|line-through", card, re.I):
                raise ValueError("Withdrawn wording")
            stamp = one(r"<date>\s*Posted:\s*([^<]+)</date>", card)
            region = visible_text(one(r"Region:\s*(.*)$", card))
            try:
                posted = datetime.strptime(stamp, "%d %b %Y").date()
            except ValueError:
                raise ValueError("Invalid posting date") from None
            if posted > generated.date():
                raise ValueError("Future posting date")
        except ValueError as exc:
            skipped.append(dict(id=key, reason=str(exc)))
            continue
        seen.add(key)
        rows.append(dict(id=key, title=title, posted=posted.isoformat(), region=region or None, url=url))
    return rows, skipped


def matches_index(row, query):
    if not query:
        return True
    title = plain(row["title"])
    # Match whole numbers in grouped titles and explicit stop lists in the linked ID.
    number = re.fullmatch(r"(?:(route|(?:bus )?stop)s? )?(\d+)", query)
    if not number:
        pattern = re.escape(query)
        if query[0].isdigit():
            pattern = r"(?<!\d)" + pattern
        if query[-1].isdigit():
            pattern += r"(?!\d)"
        return any(re.search(pattern, field) for field in (title, plain(row["region"])))
    kind, value = number.groups()
    if not kind and any(re.search(rf"\b{value}\b", field) for field in (title, plain(row["region"]))):
        return True
    label = r"routes?" if kind == "route" else r"(?:bus )?stops?"
    sources = [title] if kind == "route" else [title, plain(row["id"].split("/")[1])]
    for source in sources:
        for group in re.findall(rf"\b{label} (\d+(?:(?:, ?(?:and )?| and | ?/ ?)\d+)*)\b", source):
            if value in re.findall(r"\d+", group):
                return True
    return False


class NoticeText(HTMLParser):
    blocks = {"p", "li", "tr", "td", "th", "h2", "h3", "h4", "div", "br"}

    def __init__(self):
        super().__init__()
        self.parts = []
        self.images = []

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            image = dict(attrs)
            url = image.get("src") or ""
            if re.fullmatch(r"https://www\.transport\.act\.gov\.au/__data/assets/image/[\w./-]+", url):
                self.images.append(dict(url=url, alt=image.get("alt") or None))
        if tag in {"script", "style", "iframe", "form"}:
            raise ValueError("Unexpected embedded content")
        if tag in self.blocks:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.blocks:
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(re.sub(r"\s+", " ", data))


def detail(page, main, key, generated):
    title = visible_text(one(r'<h1 id="page_title">(.*?)</h1>', main))
    modified = one(r'"dateModified":\s*"([^"]+)"', page)
    stamp = datetime.strptime(modified, "%Y-%m-%d").date()
    body = one(r'(<div class="row main-content-row">.*)', main)
    parser = NoticeText()
    parser.feed(body)
    parser.close()
    lines = [line.strip() for line in "".join(parser.parts).splitlines() if line.strip()]
    if not title or not lines or stamp > generated.date() or "<p>" not in body:
        raise ValueError("Incomplete notice or future modification date")
    return dict(id=key, title=title, modified=stamp.isoformat(), text=lines, images=parser.images, url=PREFIX + key)


def parse(page, now, key=None):
    page = visible_html(page, keep_scripts=True, markers={"comment": page_generated_comment})
    if ("</html>" not in page or "\ufffd" in page or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I)
            or re.search(r"""\bhref\s*=\s*['"]?[^'"\s<>]*[?&](?:amp;)?page=\d+""", page, re.I)):
        raise ValueError("Incomplete or corrupt page")
    stamp = one(r"Page generated:\s*(\d+ \w+ \d{4} \d\d:\d\d:\d\d)", page)
    generated = datetime.strptime(stamp, "%d %B %Y %H:%M:%S").replace(tzinfo=ZoneInfo("Australia/Sydney"))
    if generated > now + timedelta(minutes=5):
        raise ValueError("Future page generation time")
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    main = one(r"<main\b[^>]*>(.*?)</main>", page)
    if key and re.search(r"<(?:s|strike|del)\b|line-through", main, re.I):
        raise ValueError("Withdrawn wording in service notice")
    if key:
        return generated, [detail(page, main, key, generated)], []
    rows, skipped = index_rows(main, generated)
    if not rows and not skipped and re.search(r"unavailable|unable to load|maintenance|access denied", page, re.I):
        raise ValueError("Cannot verify empty service feed")
    return generated, rows, skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--match", help="title, region, route or stop number on the index")
    mode.add_argument("--substring", help="title or region substring, including partial numbers")
    mode.add_argument("--detail", help="notice id from the index")
    parser.add_argument("--json", action="store_true")
    meta = provenance(INDEX, OWNER, licence=LICENCE)
    meta.update(scope=SCOPE, timezone="Canberra (Australia/Sydney)")
    try:
        args = parser.parse_args(argv)
        search = args.substring if args.substring is not None else args.match
        if search is not None and not plain(search):
            raise InputError("Supply part of a title or region")
        if args.detail is not None and not re.fullmatch(ID, args.detail):
            raise InputError("Use the region/slug id from the index")
        url = PREFIX + args.detail if args.detail else INDEX
        meta["source_url"] = url
        data, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.transport.act.gov.au"},
                                              timeout=15, max_bytes=500_000)
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.isoformat().replace("+00:00", "Z")
        if final.partition("#")[0].removesuffix("/") != url:
            raise ValueError("Notice redirected to another page")
        generated, rows, skipped = parse(data.decode(), now, args.detail)
        if now - generated > timedelta(days=1):
            meta["scope"] += " Page generated over 24 hours ago. Notices may have changed."
        query = plain(search)
        if args.substring is not None:
            matches = [r for r in rows if query in plain(r["title"]) or query in plain(r["region"])]
        else:
            matches = [r for r in rows if matches_index(r, query)]
        meta.update(partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    total_on_page=len(rows) + len(skipped), matched=len(matches), paging_complete=True,
                    page_generated=generated.isoformat())
        if not matches and skipped:
            raise ValueError("No verifiable matches on partial index. Check skipped notices.")
        if not rows:
            meta["scope"] += " No notices listed. Service status unknown. Check Transport Canberra before travelling."
        elif not matches:
            raise InputError("No matching index entry. Service status unknown.")
        date_key = "modified" if args.detail else "posted"
        meta["latest_data"] = max((r[date_key] for r in matches), default=None)
        payload = result_envelope(matches, meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        payload = error_envelope(3, "Australia/Sydney time zone data required", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        payload = error_envelope(6, f"Cannot verify service notices: {exc}", meta)
    if "--json" not in argv and meta.get("partial"):
        print("Notices skipped:", meta["skipped_count"], file=sys.stderr)
        for entry in meta["skipped"]:
            print(entry["id"], entry["reason"], file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(f"{OWNER} · {url}\n{LICENCE}\n{meta['scope']}")
        print(f"{len(matches)} of {meta['total_on_page']} on page generated {generated.isoformat()} · "
              f"Retrieved {meta['retrieved_at']}")
        for row in matches:
            print(f"{row['title']} · {date_key} {row[date_key]} · {row['id']}")
            if args.detail:
                print(*row["text"], sep="\n")
                for image in row["images"]:
                    print(image["alt"] or "Notice image", image["url"])
            else:
                print(row["region"] or "Region unspecified", row["url"])
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
