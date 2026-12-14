"""Parse official New Zealand Hansard listing and transcript pages."""
from __future__ import annotations

import re
import unicodedata
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse


class AccessChallengeError(ValueError):
    """Raised when Hansard HTML contains a bot/CAPTCHA access challenge."""


class _Blocks(HTMLParser):
    """Collect text blocks using HTML5 implied end-tag rules.

    ``</p>`` and ``</li>`` are optional in HTML5, so the parser keeps a small
    open-element stack: a block-level start closes an open ``<p>``, a new
    ``<li>`` closes the open ``<li>`` in the same list, and closing a parent
    element closes everything opened inside it. Heading spans are matched by
    nesting, so a nested ``</span>`` cannot end a heading early.
    """

    BLOCKS = {"h1", "h2", "h3", "h4", "p", "li"}
    # Elements whose start tag implicitly closes an open <p> (HTML5 "close a p element").
    P_CLOSERS = {
        "address", "article", "aside", "blockquote", "details", "dialog", "div", "dl", "dd", "dt",
        "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6",
        "header", "hgroup", "hr", "li", "main", "menu", "nav", "ol", "p", "pre", "section", "table", "ul",
    }
    # Non-emitting elements tracked so their end tags close what was opened inside them.
    CONTAINERS = {
        "address", "article", "aside", "blockquote", "body", "details", "dialog", "div", "dl", "dd", "dt",
        "fieldset", "figcaption", "figure", "footer", "form", "h5", "h6", "header", "hgroup", "html",
        "main", "menu", "nav", "ol", "pre", "section", "span", "table", "tbody", "td", "th", "thead", "tr", "ul",
    }
    SCOPE_BOUNDARIES = {"html", "table", "td", "th", "button"}
    LIST_SCOPE = SCOPE_BOUNDARIES | {"ul", "ol"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[tuple[str, str]] = []
        # Each frame: [source_tag, mapped_block_tag_or_None, text_parts]
        self.stack: list[list] = []
        self.title = ""
        self.in_title = False
        self.links: list[tuple[str, str]] = []
        self.link_href: str | None = None
        self.link_text: list[str] = []

    def _collector(self) -> list | None:
        for frame in reversed(self.stack):
            if frame[1] is not None:
                return frame
        return None

    def _emit(self, frame: list) -> None:
        text = " ".join("".join(frame[2]).split())
        if text:
            self.blocks.append((frame[1], text))
        frame[2] = []

    def _pop_through(self, index: int) -> None:
        while len(self.stack) > index:
            frame = self.stack.pop()
            if frame[1] is not None:
                self._emit(frame)

    def _find(self, source_tags: set[str], boundaries: set[str]) -> int | None:
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] in source_tags:
                return index
            if self.stack[index][0] in boundaries:
                return None
        return None

    def _close_p(self) -> None:
        index = self._find({"p"}, self.SCOPE_BOUNDARIES)
        if index is not None:
            self._pop_through(index)

    def handle_starttag(self, tag: str, attrs) -> None:
        raw_tag = tag.lower()
        attr_map = dict(attrs)
        if raw_tag == "title":
            self.in_title = True
        if raw_tag == "a":
            self.link_href, self.link_text = attr_map.get("href"), []
        if raw_tag == "br":
            frame = self._collector()
            if frame is not None:
                frame[2].append(" ")
            return
        classes = set((attr_map.get("class") or "").split())
        mapped: str | None = None
        if raw_tag in self.BLOCKS:
            mapped = raw_tag
        elif raw_tag == "span" and "HpsProceedingHeading" in classes:
            mapped = "h2"
        elif raw_tag == "span" and "HpsSubjectHeading" in classes:
            mapped = "h3"

        if raw_tag in self.P_CLOSERS:
            self._close_p()
        if raw_tag == "li":
            index = self._find({"li"}, self.LIST_SCOPE)
            if index is not None:
                self._pop_through(index)
        if raw_tag in {"h1", "h2", "h3", "h4", "h5", "h6"} and self.stack and self.stack[-1][0] in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._pop_through(len(self.stack) - 1)

        if mapped is not None:
            outer = self._collector()
            if outer is not None:
                # Text collected so far belongs to the outer block; any trailing
                # text after the nested block closes is collected separately.
                self._emit(outer)
            self.stack.append([raw_tag, mapped, []])
        elif raw_tag in self.CONTAINERS:
            self.stack.append([raw_tag, None, []])

    def handle_startendtag(self, tag: str, attrs) -> None:
        raw_tag = tag.lower()
        if raw_tag == "br":
            frame = self._collector()
            if frame is not None:
                frame[2].append(" ")
        elif raw_tag == "hr":
            self._close_p()

    def handle_endtag(self, tag: str) -> None:
        raw_tag = tag.lower()
        if raw_tag == "title":
            self.in_title = False
        if raw_tag in self.BLOCKS or raw_tag in self.CONTAINERS:
            for index in range(len(self.stack) - 1, -1, -1):
                if self.stack[index][0] == raw_tag:
                    self._pop_through(index)
                    break
        if raw_tag == "a" and self.link_href:
            self.links.append((self.link_href, " ".join("".join(self.link_text).split())))
            self.link_href, self.link_text = None, []

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title += data
        frame = self._collector()
        if frame is not None:
            frame[2].append(data)
        if self.link_href:
            self.link_text.append(data)

    def close(self) -> None:
        super().close()
        self._pop_through(0)


def _slug(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value.replace("—", "-").replace("–", "-")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", folded).strip("-")[:80]


# Vendor bot-manager fingerprints. Several of these (perfdrive, _Incapsula_Resource,
# challenge-platform) are also injected as script tags into normal protected pages,
# so a marker alone never makes a page "blocked": the expected Hansard content must
# be missing too, and the page must look like a challenge (title or short body).
_CHALLENGE_TITLE = re.compile(
    r"radware|perfdrive|captcha|incapsula|just a moment|attention required|access denied|"
    r"request unsuccessful|are you a (?:human|robot)|bot (?:check|manager|protection)",
    re.I,
)
_CHALLENGE_MARKER = re.compile(
    r"radware|perfdrive|captcha|awswaf|_Incapsula_Resource|incapsula|challenge-platform|cf-chl-",
    re.I,
)
_CHALLENGE_MAX_TEXT = 1500


def _fail_without_content(html: str, parser: "_Blocks", message: str) -> None:
    """Raise for a page lacking expected content: blocked if it is a challenge page, else drift."""
    visible = sum(len(text) for _, text in parser.blocks)
    if _CHALLENGE_TITLE.search(parser.title) or (_CHALLENGE_MARKER.search(html) and visible < _CHALLENGE_MAX_TEXT):
        raise AccessChallengeError("Hansard source returned an access challenge instead of the expected page")
    raise ValueError(message)


def parse_listing(html: str, source_url: str, retrieved_at: str) -> list[dict[str, object]]:
    parser = _Blocks(); parser.feed(html); parser.close()
    rows: dict[str, dict[str, object]] = {}
    for href, title in parser.links:
        match = re.search(r"/hansard-transcript/(\d{4}-\d{2}-\d{2})(?:/|$)", href)
        if not match:
            continue
        url = urljoin(source_url, href)
        if urlparse(url).hostname != "hansard.parliament.nz":
            continue
        rows[url] = {"id": match.group(1), "sitting_date": match.group(1), "title": title or f"Hansard {match.group(1)}", "source_url": url, "retrieved_at": retrieved_at}
    if not rows:
        _fail_without_content(html, parser, "Hansard listing contained no transcript links")
    return sorted(rows.values(), key=lambda row: str(row["sitting_date"]), reverse=True)


def _speaker_identity(value: str) -> tuple[str, str | None, str]:
    """Split a published parenthetical role/party from the speaker name."""
    published = value.strip()
    match = re.match(r"^(.*?)\s*\(([^()]*)\)\s*$", published)
    if not match:
        return published, None, published
    return match.group(1).strip(), match.group(2).strip() or None, published


def _speaker_turn(text: str) -> tuple[str, str | None, str, str] | None:
    addressed = re.match(r"^(?:\d+\.\s*)?((?:Rt Hon|Hon|Dr)\s+.+?(?:\([^)]*\))?)\s+to\s+(?:the\s+)?[^:]+:\s+(.+)$", text, re.I)
    if addressed:
        speaker, role, published = _speaker_identity(addressed.group(1))
        return speaker, role, published, addressed.group(2).strip()
    match = re.match(r"^(.{2,100}?):\s+(.+)$", text)
    if not match:
        return None
    speaker, role, published = _speaker_identity(match.group(1))
    if not (speaker.isupper() or re.match(r"^(?:Rt Hon|Hon|Dr)\s+", speaker, re.I) or speaker in {"SPEAKER", "ASSISTANT SPEAKER", "DEPUTY SPEAKER", "CLERK"}):
        return None
    return speaker, role, published, match.group(2).strip()


def _transcript_status(html: str, title: str, blocks: list[tuple[str, str]]) -> str:
    preamble_parts: list[str] = [title] if title else []
    for tag, text in blocks:
        if tag in {"h2", "h3"}:
            break
        preamble_parts.append(text)
    preamble = " ".join(preamble_parts)
    if re.search(r'\bclass\s*=\s*["\'][^"\']*\bdraft\b', html, re.I) or re.search(
        r"\bprovisional\b|\bdraft transcript\b|\buncorrected\b", preamble, re.I
    ):
        return "provisional"
    if re.search(r"\bcorrected transcript\b|\bcorrection\b|\bcorrected\b", preamble, re.I):
        return "corrected"
    return "official"


def parse_transcript(html: str, source_url: str, retrieved_at: str) -> dict[str, object]:
    parser = _Blocks(); parser.feed(html); parser.close()
    sitting_text = next((m.group(1) for _, text in parser.blocks if (m := re.search(r"Sitting date:\s*(\d{1,2}\s+\w+\s+\d{4})", text, re.I))), None)
    title = next((text for tag, text in parser.blocks if tag == "h1" and re.search(r"\d{4}", text)), None)
    volume = next((m.group(1) for _, text in parser.blocks if (m := re.fullmatch(r"Volume\s+(\d+)", text, re.I))), None)
    url_date = re.search(r"/hansard-transcript/(\d{4}-\d{2}-\d{2})", source_url)
    if not url_date:
        raise ValueError("Hansard transcript URL lacked a sitting date")
    if not (sitting_text or title):
        _fail_without_content(html, parser, "Hansard transcript page lacked sitting metadata")
    sitting_date = url_date.group(1)
    status = _transcript_status(html, parser.title, parser.blocks)

    debates: list[dict[str, object]] = []
    section: str | None = None
    current: dict[str, object] | None = None
    for tag, text in parser.blocks:
        if tag == "h2":
            if current: debates.append(current)
            section = text
            current = None
            continue
        if tag == "h3":
            if current: debates.append(current)
            stable_id = f"{sitting_date}-{_slug(text)}"
            current = {"id": stable_id, "section": section, "title": text, "subheadings": [], "text_blocks": [], "turns": [], "source_url": f"{source_url}#{stable_id}", "transcript_source_url": source_url, "retrieved_at": retrieved_at, "transcript_status": status}
            continue
        if tag == "h4" and current:
            current["subheadings"].append(text)
            continue
        if tag == "p" and current:
            current["text_blocks"].append(text)
            parsed = _speaker_turn(text)
            if parsed:
                speaker, role, published, spoken = parsed
                current["turns"].append({"speaker": speaker, "role_or_party": role, "speaker_as_published": published, "text": spoken, "debate_id": current["id"], "source_url": current["source_url"], "retrieved_at": retrieved_at, "transcript_status": status})
    if current: debates.append(current)
    if not debates:
        _fail_without_content(html, parser, "Hansard transcript contained no structured debate/question items")
    if not any(debate["turns"] for debate in debates):
        # A sitting transcript always records speakers; zero turns means the page
        # structure drifted (or was truncated), so fail closed instead of returning nothing.
        _fail_without_content(html, parser, "Hansard transcript contained no speaker turns")
    for debate in debates:
        debate["text"] = "\n".join(debate.pop("text_blocks"))
    return {
        "id": sitting_date, "title": title or parser.title.strip(), "sitting_date": sitting_date,
        "sitting_date_text": sitting_text, "volume": volume, "debates": debates,
        "headings": [str(item["title"]) for item in debates],
        "turns": [turn for item in debates for turn in item["turns"]],
        "text": "\n\n".join(str(item["text"]) for item in debates),
        "source_url": source_url, "retrieved_at": retrieved_at, "transcript_status": status,
    }


def oral_question_excerpt(record: dict[str, object]) -> list[dict[str, object]]:
    rows = [item for item in record["debates"] if "oral question" in str(item.get("section") or "").casefold()]
    if not rows:
        raise ValueError("No Oral Questions section found in this sitting transcript")
    return rows
