#!/usr/bin/env python3
"""Find recent headlines from the Frugal Feeds Deals category in Australia."""
import html
import argparse
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

ROOT = "https://www.frugalfeeds.com.au/"
URL = (ROOT + "wp-json/wp/v2/posts?categories=10&per_page=100&_envelope=1"
       "&_fields=id,date_gmt,modified_gmt,link,title,categories")
NOTE = ("Publication times in UTC. Amounts in AUD. Announcements can be expired or superseded. "
        "Terms, participation and current validity unknown. Personal non-commercial use only.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(ok):
    if not ok:
        raise ValueError("Unexpected Deals response")


def utc(raw):
    return datetime.strptime(raw, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def iso(value):
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def recent(reply, start, end):
    # _envelope=1 puts WordPress's own count headers in the reply beside the posts.
    require(isinstance(reply, dict) and reply["status"] == 200 and "error" not in reply)
    posts, headers = reply["body"], reply["headers"]
    total, pages = headers["X-WP-Total"], headers["X-WP-TotalPages"]
    # WordPress also answers with no posts when the category itself is gone.
    require(type(total) is int and type(pages) is int and total > 0 and pages == (total + 99) // 100)
    require(isinstance(posts, list) and len(posts) == min(total, 100))
    require((pages > 1) == ('rel="next"' in str(headers.get("Link") or "")))
    seen, links = set(), set()
    rows = []
    previous = end
    for post in posts:
        require(isinstance(post["categories"], list) and 10 in post["categories"])
        published = utc(post["date_gmt"])
        require(published <= previous)
        previous = published
        if published < start:
            continue
        modified = utc(post["modified_gmt"])
        require(published <= modified <= end)
        key = post["id"]
        require(type(key) is int and key > 0 and key not in seen)
        seen.add(key)
        link = post["link"]
        require(re.fullmatch(re.escape(ROOT) + r"\d{4}/[a-zA-Z0-9_%.-]+/", link) and link not in links)
        links.add(link)
        value = post["title"]["rendered"]
        require(isinstance(value, str))
        headline = " ".join(unescape(value).split())
        require(headline and "\ufffd" not in headline and not re.search("<[^>]+>", headline))
        rows.append(dict(headline=headline, published_at=iso(published), modified_at=iso(modified), url=link))
    # Require every post, or evidence that the descending feed passes the seven-day boundary.
    require(pages <= 1 or previous < start)
    return rows


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["recent"])
    parser.add_argument("query", nargs="?", help="part of a headline, such as a chain name")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, "Frugal Feeds", licence="Personal non-commercial use. " + ROOT + "terms-and-conditions/")

    try:
        args = parser.parse_args(argv)
        term = plain(args.query) if args.query is not None else ""
        if args.query is not None and not term:
            raise InputError("Supply headline text or omit the query")
        posts = nzfetch.fetch_json(URL, allowed_hosts={"www.frugalfeeds.com.au"}, timeout=15, max_bytes=500000, same_page=True)
        if isinstance(posts, dict) and posts.get("status") in (401, 403, 429):
            raise nzfetch.Blocked(f"Frugal Feeds API refused request (HTTP {posts['status']})")
        empty_page.no_error(posts)
        end = (now or datetime.now(timezone.utc)).replace(microsecond=0)
        start = end - timedelta(days=7)
        rows = recent(posts, start, end)
        matches = [r for r in rows if term in plain(r["headline"])]
        if rows and not matches:
            raise InputError("No matching Deals headline published in the last seven days")
        return result_envelope(matches, dict(meta(), total=len(matches), listed=len(rows), paging_complete=True,
                                             window_start=iso(start), window_end=iso(end), note=NOTE if rows else
                                             "No Deals posts listed in the seven-day window. Current offers are unknown. " + NOTE,
                                             latest_data=matches[0]["published_at"] if matches else None))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.UnexpectedReply:
        return error_envelope(6, "Invalid JSON from Frugal Feeds", meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError):
        return error_envelope(6, "Changed, stale or incomplete seven-day Deals feed", meta())


def main(argv):
    data = lookup(argv)
    error = data.get("error")
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**info))
        print("{total} of {listed} headlines from {window_start} to {window_end} | {note}".format(**info))
        for row in data["results"]:
            print("{published_at} | {headline} | updated {modified_at}\n{url}".format(**row))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
