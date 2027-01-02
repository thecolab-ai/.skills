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
    markup = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=3_000_000, same_page=True)
    page = empty_page.read(markup)
    if not page.ended:
        raise ValueError("the page is cut off")
    page.markup = markup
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


def marker(position: int, style: str) -> str:
    """The number or letter a browser shows beside a list item."""
    if style == "a" and position <= 26:
        return f"({chr(96 + position)})"
    if style == "i" and position <= 10:
        return f"({('i', 'ii', 'iii', 'iv', 'v', 'vi', 'vii', 'viii', 'ix', 'x')[position - 1]})"
    return f"({position})"


def prose(page: empty_page.Page, root: empty_page.Node) -> str:
    """The displayed text with its list numbering, which the notices refer to ("in place of (1) to (4)")."""
    out: list[str] = []
    line: list[str] = []

    def end(indent: str) -> None:
        text = " ".join("".join(line).split())
        if not re.fullmatch(r"\(\w+\)|-|", text):  # a number waits for the paragraph it belongs to
            out.append(indent + text)
            line.clear()

    def visit(node, indent: str, inside: list | None = None) -> None:
        for child in node.children if inside is None else inside:
            if isinstance(child, str):
                line.append(child)
            elif "nonvisual-indicator" in child.classes() or not page.displayed(child):
                continue
            elif child.tag in ("ol", "ul"):
                end(indent)
                style = child.get("type").lower()
                if "roman" in child.get("style"):
                    style = "i"
                elif "alpha" in child.get("style"):
                    style = "a"
                start = child.get("start")
                number = int(start) if start.isdigit() else 1
                deeper = indent + "  "
                for item in child.children:
                    if isinstance(item, str) or item.tag != "li":
                        continue
                    line.append((marker(number, style) if child.tag == "ol" else "-") + " ")
                    visit(item, deeper)
                    end(deeper)
                    line.clear()
                    number += 1
            elif child.tag in empty_page.BLOCK:
                end(indent)
                visit(child, indent)
                end(indent)
            else:
                visit(child, indent)

    visit(root, "", [root])
    end("")
    return "\n".join(out)


def day(text: str) -> str:
    """A date written as "1 September 2026", as an ISO date."""
    return datetime.strptime(" ".join(text.split()), "%d %B %Y").date().isoformat()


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


def meta(url: str, latest_data: str | None = None) -> dict:
    out: dict = provenance(url, OWNER, licence=LICENCE, latest_data=latest_data)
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
