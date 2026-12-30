#!/usr/bin/env python3
"""Read the Temuka Saleyards All Sales listings."""
import html
import unicodedata
import argparse
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

URL = "https://www.temukasales.co.nz/sales"
NOTE = ("Sale dates and schedule notes as listed, assumed Pacific/Auckland. "
        "Update date unknown. Missing times and whether a sale will proceed are unknown. "
        "Only the All Sales page is covered.")


class InputError(Exception):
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


def clean(text):
    return " ".join(unescape(text).split())


def parse(page, today, skipped=None):
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--(?! #events-page -->).*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    visible = clean(re.sub(r"<script\b.*?</script>|<[^>]*>", " ", page, flags=re.I | re.S))
    if re.search(r"\b(?:service unavailable|temporarily unavailable|something went wrong|internal server error"
                 r"|bad gateway|error loading|failed to load|unable to load|site under maintenance)\b", visible, re.I):
        raise ValueError("Source reports a loading error")
    if (not page.rstrip().endswith("</html>") or page.count("<h1>All Sales</h1>") != 1
            or re.search(r"""rel\s*=\s*['"]?next\b|paginat|load.more|[?&]page=""", page, re.I)):
        raise ValueError("Incomplete, changed or paged calendar")
    section, = re.findall(r'<div id="events-page"[^>]*>(.*?)</div> <!-- #events-page -->', page, re.S)
    if re.search(r"<time\b", page.replace(section, "", 1), re.I):
        raise ValueError("Unaccounted dates outside the sales calendar")
    section = re.sub(r"<!--.*?-->", "", section, flags=re.S)
    card = re.compile(r'<article id="aid-(\d+)" class="clearfix">(.*?)</article>', re.S)
    cards = card.findall(section)
    if not section.strip() and not re.search(r"<article|event-title|unavailable|maintenance", page, re.I):
        return []
    if not cards or card.sub("", section).strip() or len(cards) != section.count("<article"):
        raise ValueError("Unrecognised sales listing")
    rows = []
    seen = set()
    for ident, content in cards:
        if ident in seen:
            raise ValueError("Duplicate sale ID")
        seen.add(ident)
        try:
            rows.append(sale(ident, content, today))
        except ValueError:
            name = re.search(r'<span class="event-title">([^<]+)</span>', content)
            skipped.append(f"{ident} {clean(name[1]) if name else ''}".strip())
    if not rows:
        raise ValueError("No readable sale records")
    return rows


def sale(ident, content, today):
    if "\ufffd" in content or re.search(r"<(?:del|s|strike)\b|line-through", content, re.I):
        raise ValueError("Damaged or withdrawn sale information")
    stamp, label, name = single_headline(content)
    date = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S").date()
    if date != datetime.strptime(label, "%b %d, %Y").date() or not clean(name):
        raise ValueError("Inconsistent sale date or missing title")
    # A midnight timestamp can mean 'to be confirmed'. Only quote visible times.
    body, = re.findall(r'<div class="article-body">(.*?)</div>', content, re.S)
    if re.search(r"<(?:script|style|div|img|iframe)\b", body, re.I):
        raise ValueError("Changed sale note layout")
    note = clean(re.sub("<[^>]+>", " ", body))
    if not note:
        raise ValueError("Missing sale note")
    link = re.search(r'<a href="(/(?:sales|tessco)/[a-zA-Z0-9/-]+)" class="findoutmore"', content)
    return dict(sale_id=ident, date=date.isoformat(), title=clean(name),
                schedule_note=note, past_date=date < today,
                detail_url="https://www.temukasales.co.nz" + link[1] if link else None)


def single_headline(content):
    if len(re.findall(r"<time\b", content, re.I)) != 1:
        raise ValueError("Ambiguous sale date")
    headline, = re.findall(r'<h3><time datetime="([^"]+)">([^<]+)</time>'
                           r'<span class="event-title">([^<]+)</span></h3>', content)
    return headline


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.temukasales.co.nz"}, timeout=18, max_bytes=500_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source")
    return body.decode("utf-8", "replace")


def read(argv):
    meta = provenance(URL, "TESSCO South Canterbury Ltd")
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--title", help="substring of the published sale title")
        parser.add_argument("--search", help="substring of the title or schedule note")
        parser.add_argument("--date", help="local sale date YYYY-MM-DD")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        title = plain(args.title)
        if args.title is not None and not title:
            raise InputError("Supply a nonblank sale title")
        term = plain(args.search)
        if args.search is not None and not term:
            raise InputError("Supply nonblank search text")
        if args.date is not None:
            try:
                if datetime.strptime(args.date, "%Y-%m-%d").date().isoformat() != args.date:
                    raise ValueError
            except ValueError:
                raise InputError("Use a valid YYYY-MM-DD date")
        page = fetch(URL)
        skipped = []
        rows = parse(page, datetime.now(NZ).date(), skipped)
        meta.update(scope=NOTE, total=len(rows) + len(skipped), paging_complete=True,
                    skipped_count=len(skipped), skipped=skipped,
                    first_sale_date=min((r["date"] for r in rows), default=None),
                    last_sale_date=max((r["date"] for r in rows), default=None))
        if skipped:
            meta["scope"] += f" Skipped {len(skipped)} unreadable sales: " + ", ".join(skipped)
        elif not rows:
            meta["scope"] += " No sales listed. Upcoming sales unknown."
        elif all(r["past_date"] for r in rows):
            meta["scope"] += " Calendar contains only past dates. Upcoming sales unknown."
        result = [r for r in rows if title in plain(r["title"])
                  and (term in plain(r["title"]) or term in plain(r["schedule_note"]))
                  and (args.date is None or r["date"] == args.date)]
        if not result and skipped:
            raise ValueError(f"Cannot verify matches. Skipped {len(skipped)}: " + ", ".join(skipped))
        if rows and not result:
            raise InputError("No matching listing on the current Temuka All Sales page")
        meta["returned"] = len(result)
        return result_envelope(result, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Invalid Temuka calendar: {exc}", meta)


def main(argv):
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"Temuka Saleyards | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total']} listings on one page | {meta['scope']}")
        for row in data["results"]:
            flag = " (past date)" if row["past_date"] else ""
            print(f"{row['date']}{flag} | {row['title']} | {row['schedule_note']}")
            if row["detail_url"]:
                print(row["detail_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
