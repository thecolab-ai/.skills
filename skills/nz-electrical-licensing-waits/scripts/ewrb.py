"""Fetch one Electrical Workers Registration Board page and describe where it came from."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402
from provenance import error_envelope, provenance  # noqa: E402

HOST = "www.ewrb.govt.nz"
ROOT = f"https://{HOST}"
OWNER = "Electrical Workers Registration Board"
LICENCE = f"Crown copyright. Free reuse with the source and copyright acknowledged: {ROOT}/about-us/copyright/"


class Invalid(ValueError):
    """The question cannot be asked as given."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text) -> str:
    """Text for comparing only: case, macrons, quotes and punctuation no longer matter."""
    text = unicodedata.normalize("NFKD", re.sub("['’‘]", "", str(text or "")))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.casefold()).split())


def fetch(url: str) -> empty_page.Page:
    page = empty_page.read(nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=3_000_000, same_page=True))
    if not page.ended:
        raise ValueError("the page is cut off")
    return page


def article(page: empty_page.Page, heading: str | None = None) -> empty_page.Node:
    """The article of the page that was asked for. Anything else, such as a challenge, is refused."""
    found = page.find("#main-article")
    if len(found) != 1:
        raise ValueError("the page has no main article")
    title = next((words(page, node) for node in found[0].walk() if node.tag == "h1"), "")
    if heading and plain(heading) != plain(title):
        raise ValueError(f"expected the page {heading!r}, found {title!r}")
    return found[0]


def words(page: empty_page.Page, node: empty_page.Node) -> str:
    return " ".join(page.lines(node))


def changed(page: empty_page.Page) -> str | None:
    """When the page was last modified, in New Zealand time, if it says so."""
    for node in page.root.walk():
        if node.tag == "meta" and node.get("property") == "article:modified_time":
            try:
                return datetime.strptime(node.get("content").strip(), "%Y-%m-%d %H:%M:%S").replace(tzinfo=nztime.NZ).isoformat()
            except ValueError:
                return None
    return None


def announcement(page: empty_page.Page) -> str | None:
    """The banner the Board shows on every page, such as its holiday closure."""
    return " ".join(words(page, node) for node in page.find(".announcement-text")) or None


def meta(url: str, latest: str | None = None) -> dict:
    out: dict = provenance(url, OWNER, licence=LICENCE, latest_data=latest)
    out["timezone"] = "Pacific/Auckland"
    return out


def guard(url: str, work, argv: list[str]) -> dict:
    """Run *work* and turn every expected failure into the error envelope."""
    try:
        return work(argv)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta(url))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta(url), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
        return error_envelope(6, f"The EWRB page could not be read as expected: {exc}", meta(url))


def emit(data: dict, argv: list[str], show) -> int:
    if "--json" in argv:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    elif "error" in data:
        wait = data["error"].get("retry_after")
        print(data["error"]["message"] + (f" (retry after: {wait})" if wait else ""), file=sys.stderr)
        print(f"Source: {data['meta']['source_url']} (tried {data['meta']['retrieved_at']})", file=sys.stderr)
    else:
        show(data)
        info = data["meta"]
        if info.get("site_announcement"):
            print(f"Notice on the site: {info['site_announcement']}")
        print(f"Source: {info['source_url']}, retrieved {info['retrieved_at']}. © Crown copyright, {OWNER}.")
    return data.get("error", {}).get("code", 0)
