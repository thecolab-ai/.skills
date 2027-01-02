"""Fetch a page, prove it arrived whole, and read parts of it."""
from __future__ import annotations

from datetime import datetime
import re
import unicodedata

from runner import SourceChanged, nzfetch  # sets the path to lib/
import empty_page

DAYS = ("%d %b %Y", "%d %B %Y", "%d/%m/%Y", "%Y-%m-%d")


def get(url, hosts, *, damage=()):
    """One page as a tree. A cut-off page or an error page is refused."""
    markup = nzfetch.fetch_text(url, allowed_hosts=hosts, timeout=20, max_bytes=3_000_000, same_page=True)
    try:
        empty_page.whole(markup, damage=damage)
    except ValueError as exc:
        raise SourceChanged(f"The page {url} did not arrive whole or is built differently now: {exc}") from exc
    page = empty_page.read(markup)
    for alert in page.find("[role=alert]"):
        if page.displayed(alert) and page.lines(alert):
            raise SourceChanged(f"The page {url} shows an alert: {' '.join(page.lines(alert))[:200]}")
    return page


def one(page, selector, what):
    """The only displayed element a selector finds."""
    found = [node for node in page.find(selector) if page.displayed(node)]
    if len(found) != 1:
        raise SourceChanged(f"Expected one {what} on the page and found {len(found)}. The site may have changed.")
    return found[0]


def within(node, tag, name=None):
    """Elements of a tag, and optionally a class, below a node."""
    return [part for part in node.walk() if part is not node and part.tag == tag and (name is None or name in part.classes())]


def text(page, node):
    """The displayed text of a node on one line, or None when it is blank."""
    return " ".join(page.lines(node)) or None


def day(value):
    """An ISO date from a written one. A blank is None. Anything unreadable is a ValueError."""
    value = " ".join((value or "").split())
    if not value:
        return None
    value = re.sub(r"\bSept\b", "Sep", re.sub(r"^(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,? ", "", value))
    for shape in DAYS:
        try:
            return datetime.strptime(value, shape).date().isoformat()
        except ValueError:
            pass
    raise ValueError(f"unreadable date {value!r}")


def fold(value):
    """Text for comparing: case, accents, macrons, dashes and quotes do not matter."""
    value = unicodedata.normalize("NFKD", str(value or ""))
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(re.sub(r"[^\w$.]+", " ", re.sub("['\u2018\u2019\u02bc]", "", value.casefold())).split())


def matches(wanted, value):
    """Whether the words asked for appear in a value, in order, from the start of a word."""
    return f" {fold(wanted)}" in f" {fold(value)}"
