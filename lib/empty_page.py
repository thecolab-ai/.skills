"""Checks an HTML page must pass before a skill may say it lists nothing (stdlib only).

An empty answer is only true when the page itself, as a reader sees it, says so. Text in
scripts, comments, templates and hidden elements does not count, and neither does a page
that failed to load, was cut short or carries on elsewhere. Every check raises
``ValueError`` so callers report it as a changed source (exit 6), never as no results.

    import empty_page
    empty_page.check(page, notice="No results found", query=args.name)
    empty_page.no_next_page(page)   # for populated pages read as the whole list
"""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser

VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
# End tags HTML lets a page leave out. An unclosed row or cell is still refused, see ROWS.
OPTIONAL = frozenset("p li dt dd option optgroup rt rp colgroup caption html head body".split())
ROWS = frozenset("table thead tbody tfoot tr td th".split())
UNSEEN = frozenset("script style template noscript head title".split())
HIDDEN_CLASSES = frozenset("hidden hide d-none is-hidden visually-hidden".split())

FAILURE = re.compile(
    r"\bunavailable\b|\bunable to\b(?! (?:attend|travel))"
    r"|\b(?:could ?n[o']t|cannot|can ?not|can't|did ?n[o']t|failed to|failure to|error)\b[^.!?]{0,40}"
    r"\b(?:load|loading|loaded|retriev\w*|fetch\w*|display\w*|connect\w*|process\w*|complet\w*)\b"
    r"|\b(?:loading|load|search|server|database|service|system|application|connection|request) "
    r"(?:has |have )?(?:error|failed|failure|timed out)\b"
    r"|\btry again\b|\btechnical (?:difficult|issue|problem|error|fault)|\berror (?:has )?occurred\b"
    r"|\bsomething went wrong\b|\b(?:under|for|scheduled) maintenance\b|\btemporarily (?:closed|offline|down)\b"
    r"|\bnot responding\b|\bout of service\b|\b(?:currently|temporarily) offline\b",
    re.I,
)
NEXT_CLASS = re.compile(r"(?:(?!prev)[a-z0-9]+[-_]+)*next(?:[-_]*(?:page|link|posts?|postslink|btn|button|item))*", re.I)
NEXT_WORDS = re.compile(
    r"\W*(?:go to (?:the )?)?(?:next(?: (?:page|\d+|results?|entries|set))*|older(?: (?:posts?|entries|items))?"
    r"|load more|(?:(?:load|show|view|see) )?more (?:results|items|entries))\W*", re.I)


def _words(text: str) -> str:
    text = re.sub("[\u2018\u2019\u02bc]", "'", html.unescape(text))
    return " ".join(re.sub("[\u200b\u200e\u200f\ufeff]", "", text).split())


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.open: list[tuple[str, bool, bool]] = []  # tag, hidden, inside a "next" item
        self.shown: list[str] = []
        self.everything: list[str] = []
        self.values: list[str] = []
        self.faults: list[str] = []
        self.next: list[str] = []
        self._link: tuple[str, list[str]] | None = None

    def handle_starttag(self, tag, attrs):
        given = {name: value or "" for name, value in reversed(attrs)}
        tokens = given.get("class", "").lower().split()
        inherited = self.open[-1][1] if self.open else False
        marked = self.open[-1][2] if self.open else False
        style = re.sub(r"\s", "", given.get("style", "").lower())
        hidden = (inherited or tag in UNSEEN or "hidden" in given or bool(HIDDEN_CLASSES & set(tokens))
                  or "display:none" in style or "visibility:hidden" in style)
        named = any(NEXT_CLASS.fullmatch(token) for token in tokens)
        off = "disabled" in given or given.get("aria-disabled", "").lower() == "true" or any(
            "disabled" in token for token in tokens)
        if tag in ("a", "link", "area", "button"):
            href = given.get("href", "").strip()
            real = bool(href) and not href.startswith("#") and not href.lower().startswith("javascript:")
            label = given.get("aria-label", "") or given.get("title", "")
            if "next" in given.get("rel", "").lower().split():
                self.next.append(href or "rel=next")
            elif real and not off:
                if named or marked or (label and NEXT_WORDS.fullmatch(_words(label))):
                    self.next.append(href)
                self._link = (href, [])
        for name in ("value", "placeholder"):
            if name in given and tag in ("input", "option", "button") and given.get("type", "").lower() != "hidden":
                self.values.append(_words(given[name]))
        if tag not in VOID:
            self.open.append((tag, hidden, (marked or named) and not off))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.open.pop()

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if tag == "a" and self._link:
            href, words = self._link
            self._link = None
            if NEXT_WORDS.fullmatch(_words(" ".join(words))):
                self.next.append(href)
        for depth in range(len(self.open) - 1, -1, -1):
            if self.open[depth][0] == tag:
                self.faults += [f"<{name}> not closed" for name, *_ in self.open[depth + 1:] if name not in OPTIONAL]
                del self.open[depth:]
                return
        if tag not in OPTIONAL:
            self.faults.append(f"</{tag}> not opened")

    def handle_data(self, data):
        if self._link:
            self._link[1].append(data)
        self.everything.append(data)
        if not (self.open and self.open[-1][1]):
            self.shown.append(data)


def _read(markup: str) -> _Reader:
    reader = _Reader()
    reader.feed(markup)
    # Text still held back here is a tag or comment that never ended.
    if reader.rawdata.strip() and re.match(r"\s*<[!/a-z]", reader.rawdata, re.I):
        reader.faults.append("page ends inside a tag")
    reader.close()
    reader.faults += [f"<{name}> not closed" for name, *_ in reader.open if name not in OPTIONAL]
    return reader


def visible(markup: str) -> str:
    """The words a reader sees, single-spaced: no scripts, comments, templates or hidden parts."""
    return _words(" ".join(_read(markup).shown))


def next_page(markup: str) -> str | None:
    """Where the page says its list carries on, however the link is quoted, ordered or labelled."""
    found = _read(markup).next
    return found[0] if found else None


def no_next_page(markup: str) -> None:
    link = next_page(markup)
    if link is not None:
        raise ValueError(f"Unread next page: {link[:120]}")


def whole(markup: str) -> None:
    """Every element that needs closing is closed, in order."""
    faults = _read(markup).faults
    if faults:
        raise ValueError(f"Malformed page: {faults[0]}")


def no_failure(markup: str) -> None:
    """Nothing a reader sees says that the list did not load."""
    found = FAILURE.search(visible(markup))
    if found:
        raise ValueError(f"The page reports a loading problem: {found[0]}")


def same(text: str) -> str:
    """For comparing a query with its echo: case, quotes and spacing do not matter."""
    return re.sub("[\"'\u201c\u201d]", "", _words(text)).casefold()


def check(page: str, *, region: str | None = None, notice: str | None = None, query: str | None = None) -> None:
    """Refuse *page* unless it shows a finished, empty list.

    ``region``  the part of the page holding the list, when the rest is known to be untidy or to
                carry unrelated wording. It is checked for damage and loading problems; the default
                is the page. The next-page check always covers the whole page.
    ``notice``  words the region must visibly show (its own "no results" text).
    ``query``   what was asked for. The page must show it back, in its text or a visible form field.
    """
    if not re.search(r"</html\s*>\s*(?:<!--(?:(?!-->).)*-->\s*)*$", page, re.I | re.S) or "\ufffd" in page:
        raise ValueError("Incomplete page")
    part = page if region is None else region
    no_next_page(page)
    whole(part)
    no_failure(part)
    if notice is not None and same(notice) not in same(visible(part)):
        raise ValueError("The page does not visibly say that nothing is listed")
    if query is not None:
        reader = _read(page)
        wanted = same(query)
        said = re.search(rf"(?<!\w){re.escape(wanted)}(?!\w)", same(" ".join(reader.shown)))
        if not wanted or not (said or wanted in map(same, reader.values)):
            raise ValueError("The page answers a different search")
