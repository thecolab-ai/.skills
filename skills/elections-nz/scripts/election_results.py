"""Parse specific Electoral Commission exports and finance-document pages."""
from __future__ import annotations

import csv
import io
import math
import re
import unicodedata
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

ELECTIONS_HOSTS = frozenset({"elections.nz", "www.elections.nz"})
_BLOCK_TAGS = frozenset({"section", "article", "tr", "li"})
_BREAK_TAGS = frozenset({
    "br", "p", "div", "td", "th", "tr", "li", "ul", "ol",
    "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
    "header", "footer", "table", "thead", "tbody", "dt", "dd",
    "hr", "pre", "blockquote",
})


def _parse_float(raw: str) -> float:
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError(f"non-finite numeric value in election results export: {raw!r}")
    return value


def _csv_rows(text: str) -> list[list[str]]:
    return [[cell.strip() for cell in row] for row in csv.reader(io.StringIO(text.lstrip("\ufeff"))) if any(cell.strip() for cell in row)]


def _record(values: dict[str, object], source_url: str, retrieved_at: str) -> dict[str, object]:
    return {**values, "source_url": source_url, "retrieved_at": retrieved_at, "result_status": "official final"}


def parse_overall_results(text: str, source_url: str, retrieved_at: str) -> list[dict[str, object]]:
    rows = _csv_rows(text)
    start = next((index for index, row in enumerate(rows) if row and row[0] == "Parties(Grouped)"), None)
    if start is None:
        raise ValueError("overall-results export is missing the Parties(Grouped) header")
    results: list[dict[str, object]] = []
    category: str | None = None
    for row in rows[start + 1 :]:
        padded = row + [""] * (9 - len(row))
        if padded[0] == "State of the Parties":
            break
        if padded[0] in {"Registered Parties with List", "Unregistered Parties"}:
            category = padded[0]
            continue
        if not padded[0] or not re.fullmatch(r"-?\d+", padded[1] or ""):
            continue
        results.append(_record({
            "party": padded[0], "category": category, "list_seats": int(padded[1]),
            "party_votes": int(padded[2] or 0), "party_vote_percentage": _parse_float(padded[3] or "0"),
            "party_list_size": int(padded[4] or 0), "electorate_seats": int(padded[5] or 0),
            "electorate_votes": int(padded[6] or 0), "electorate_vote_percentage": _parse_float(padded[7] or "0"),
            "electorate_candidates": int(padded[8] or 0), "total_seats": int(padded[1]) + int(padded[5] or 0),
        }, source_url, retrieved_at))
    if not results:
        raise ValueError("overall-results export contained no party records")
    return results


def parse_turnout(text: str, source_url: str, retrieved_at: str) -> list[dict[str, object]]:
    rows = _csv_rows(text)
    start = next((index for index, row in enumerate(rows) if row and row[0] == "Electoral District"), None)
    if start is None:
        raise ValueError("turnout export is missing the Electoral District header")
    names = (
        "electorate", "ordinary_valid_votes", "special_valid_votes", "valid_votes", "ordinary_informal_votes",
        "special_informal_votes", "informal_votes", "ordinary_disallowed_votes", "special_disallowed_votes",
        "total_votes_cast", "electors_on_master_roll", "electoral_population", "turnout_percentage", "informal_percentage",
    )
    results: list[dict[str, object]] = []
    for row in rows[start + 1 :]:
        if row and row[0].startswith("("):
            continue
        if len(row) < len(names) or not row[0] or not row[1].replace(",", "").isdigit():
            continue
        values: dict[str, object] = {"electorate": row[0]}
        for index, name in enumerate(names[1:], 1):
            raw = row[index].replace(",", "")
            values[name] = _parse_float(raw) if "percentage" in name else int(raw)
        results.append(_record(values, source_url, retrieved_at))
    if not results:
        raise ValueError("turnout export contained no electorate records")
    return results


def parse_winning_candidates(text: str, source_url: str, retrieved_at: str) -> list[dict[str, object]]:
    rows = _csv_rows(text)
    header = next((index for index, row in enumerate(rows) if row and row[0] == "Electoral District" and "Electorate Candidate" in row), None)
    if header is None:
        raise ValueError("winning-candidates export is missing its header")
    results = []
    for row in rows[header + 1 :]:
        padded = row + [""] * (7 - len(row))
        if not padded[0] or not padded[3].replace(",", "").isdigit():
            continue
        results.append(_record({
            "electorate": padded[0], "candidate": padded[1], "party": padded[2],
            "valid_votes": int(padded[3].replace(",", "")), "majority": int(padded[4].replace(",", "") or 0),
            "vote_percentage": _parse_float(padded[5].rstrip("%") or "0"), "on_party_list": padded[6].casefold() == "yes",
        }, source_url, retrieved_at))
    if not results:
        raise ValueError("winning-candidates export contained no candidate records")
    return results


def normalise_name(value: str) -> str:
    # Remove combining marks after compatibility decomposition so an ASCII
    # query such as "Chloe" matches the published "Chlöe" spelling without
    # splitting the name into the false tokens "chlo e".
    folded = "".join(
        character
        for character in unicodedata.normalize("NFKD", value)
        if not unicodedata.combining(character)
    ).casefold()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", folded).split())


def candidate_matches(candidate: str, query: str) -> bool:
    forms = {normalise_name(candidate)}
    if "," in candidate:
        family, given = candidate.split(",", 1)
        forms.add(normalise_name(f"{given} {family}"))
    needle = normalise_name(query)
    tokens = needle.split()
    return any(needle in form or all(token in form.split() for token in tokens) for form in forms)


def _allowed_document_hosts(source_url: str) -> frozenset[str]:
    host = (urlparse(source_url).hostname or "").lower()
    if not host:
        return frozenset()
    if host in ELECTIONS_HOSTS:
        return ELECTIONS_HOSTS
    return frozenset({host})


_HEADING_TAGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}


def _squash(parts: list[str]) -> str:
    return " ".join("".join(parts).split())


class _DocumentLinkParser(HTMLParser):
    """Extract document links with the block chain and headings that precede them.

    Each ``section|article|tr|li`` block records its full text, its *own* text
    (text not inside a nested block) and a stack of the headings that sit
    directly in it. Every link records the chain of enclosing blocks from the
    innermost outwards plus a snapshot of each block's heading stack at the
    point the link starts, so a party heading in an outer section still governs
    links inside nested rows or list items.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.root: dict[str, object] = self._new_block(None)
        self.block_stack: list[dict[str, object]] = [self.root]
        self.blocks: list[dict[str, object]] = []
        self.links: list[dict[str, object]] = []
        self.active_link: dict[str, object] | None = None
        self.active_heading: dict[str, object] | None = None

    @staticmethod
    def _new_block(tag: str | None) -> dict[str, object]:
        return {"tag": tag, "parts": [], "own_parts": [], "headings": []}

    def _append_text(self, text: str) -> None:
        for block in self.block_stack:
            block["parts"].append(text)  # type: ignore[union-attr]
        self.block_stack[-1]["own_parts"].append(text)  # type: ignore[union-attr]
        if self.active_link is not None:
            self.active_link["parts"].append(text)  # type: ignore[union-attr]
        if self.active_heading is not None:
            self.active_heading["parts"].append(text)  # type: ignore[union-attr]

    def _flush_link(self) -> None:
        if self.active_link is None:
            return
        self.active_link["title"] = _squash(self.active_link.pop("parts"))  # type: ignore[arg-type]
        self.links.append(self.active_link)
        self.active_link = None

    def _flush_heading(self) -> None:
        heading = self.active_heading
        if heading is None:
            return
        self.active_heading = None
        text = _squash(heading["parts"])  # type: ignore[arg-type]
        owner = heading["owner"]
        if not text or owner not in self.block_stack:
            return
        stack = owner["headings"]  # type: ignore[index]
        level = heading["level"]
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, text))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in {"script", "style"}:
            self.skip += 1
            return
        if self.skip:
            return
        if tag in _BREAK_TAGS:
            self._append_text(" ")
        if tag in _HEADING_TAGS:
            self._flush_heading()
            self.active_heading = {"level": _HEADING_TAGS[tag], "parts": [], "owner": self.block_stack[-1]}
        if tag in _BLOCK_TAGS:
            block = self._new_block(tag)
            self.block_stack.append(block)
            self.blocks.append(block)
        if tag == "a":
            self._flush_link()
            href = (dict(attrs).get("href") or "").strip()
            if href:
                self.active_link = {
                    "href": href,
                    "parts": [],
                    "chain": [
                        (block, tuple(block["headings"]))  # type: ignore[arg-type]
                        for block in reversed(self.block_stack)
                    ],
                }

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self._append_text(data)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in {"script", "style"}:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if tag in _BREAK_TAGS:
            self._append_text(" ")
        if tag == "a":
            self._flush_link()
        if tag in _HEADING_TAGS:
            self._flush_heading()
        if tag in _BLOCK_TAGS:
            for index in range(len(self.block_stack) - 1, 0, -1):
                if self.block_stack[index]["tag"] == tag:
                    if self.active_heading is not None and self.active_heading["owner"] in self.block_stack[index:]:
                        self._flush_heading()
                    del self.block_stack[index:]
                    break

    def close(self) -> None:
        super().close()
        self._flush_link()
        self._flush_heading()


# Words that describe a reporting period or document type, never a party.
# A heading made only of these (plus numbers) is a period subheading such as
# "2025 returns" or "Year ended 31 December 2024". Any other word, e.g.
# "New Zealand First 2025" or "Labour Party 2025", names a subject and so
# disowns the link.
_PERIOD_WORDS = frozenset("""
    a an and as at by for from in of on the to
    annual audited byelection by-election election elections general interim
    period periods quarter quarterly year years yearly month months ended ending end
    financial return returns report reports statement statements summary
    disclosure disclosures document documents file files filed published
    donation donations donor donors contribution contributions loan loans
    expense expenses transaction transactions received receipts
    party parties previous past latest current earlier older archive archived
    january february march april may june july august september october november december
    jan feb mar apr jun jul aug sep sept oct nov dec
    q1 q2 q3 q4 h1 h2 st nd rd th
""".split())
_PERIOD_TOKEN_RE = re.compile(r"[^\W_]+(?:-[^\W_]+)*")


_PERIOD_YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
# Words that only occur in party or candidate names, never in a reporting
# period label. A dated heading containing one of these names a subject
# ("New Zealand First 2025", "Independent candidates 2023"). "ACT" and "TOP"
# only count in capitals so "Electoral Act 1993" or "top" stay neutral.
_PARTY_NAME_WORDS = frozenset("""
    party parties green greens labour national first zealand nz māori maori pāti pati
    opportunity loyal outdoors democrats democratic alliance conservative conservatives
    freedoms freedom vision newzeal cannabis legalise animal justice mana social credit
    independent independents candidates
""".split())
_PARTY_ACRONYM_RE = re.compile(r"\b(?:ACT|TOP)\b")
_OTHER_PARTIES_RE = re.compile(r"\bother\s+part(?:y|ies)\b", re.IGNORECASE)


def _is_period_heading(text: str) -> bool:
    """True for reporting-period subheadings that cannot themselves name a party.

    Either every word is period/document vocabulary ("Annual returns",
    "Year ended 31 December 2024"), or the heading carries a year and no word
    that names a party ("2025 returns (PDF)", "Amended returns 2025").
    """
    tokens = _PERIOD_TOKEN_RE.findall(text.casefold())
    if not tokens:
        return False
    if all(
        token in _PERIOD_WORDS or token.isdigit() or re.fullmatch(r"\d+(?:st|nd|rd|th)", token)
        for token in tokens
    ):
        # "Other parties 2025" is all period words but names other parties.
        return not _OTHER_PARTIES_RE.search(text)
    if not _PERIOD_YEAR_RE.search(text):
        return False
    if _PARTY_ACRONYM_RE.search(text):
        return False
    return not any(token in _PARTY_NAME_WORDS for token in tokens)


def _link_context(link: dict[str, object], needle: str, page_has_blocks: bool) -> str | None:
    """Return the matching context for a link, or None when the query does not govern it.

    Walk the enclosing blocks from the innermost outwards:
    - the innermost block matches on its full text (row/item/section naming the party);
    - any block whose nearest preceding headings exist decides the link: it matches
      when one of those headings names the query, otherwise the link belongs to a
      different heading and is rejected;
    - an outer block without headings matches on its own text (text outside nested
      blocks, e.g. ``<li>Party<ul><li><a>``); otherwise keep walking.
    The page root only contributes headings, unless the page has no blocks at all.
    """
    chain = link["chain"]
    assert isinstance(chain, list)
    innermost_text = _squash(chain[0][0]["parts"])
    under_other_heading = False
    for depth, (block, headings) in enumerate(chain):
        is_root = block["tag"] is None
        if depth == 0 and (not is_root or not page_has_blocks):
            if needle in innermost_text.casefold():
                return innermost_text
        if headings:
            heading_text = " ".join(text for _, text in headings)
            if needle in heading_text.casefold():
                return " ".join(f"{heading_text} {innermost_text}".split()) if depth else innermost_text
            # A reporting-period subheading (e.g. "2025 returns") does not disown
            # the link; an enclosing block's heading may still name the party.
            # Any other non-matching heading names a different subject.
            if not _is_period_heading(heading_text):
                return None
            under_other_heading = True
            continue
        if depth and not is_root and not under_other_heading:
            own_text = _squash(block["own_parts"])
            if needle in own_text.casefold():
                return " ".join(f"{own_text} {innermost_text}".split())
    return None


def parse_document_links(html: str, source_url: str, retrieved_at: str, query: str) -> list[dict[str, object]]:
    allowed_hosts = _allowed_document_hosts(source_url)
    parser = _DocumentLinkParser()
    parser.feed(html)
    parser.close()
    needle = query.casefold()
    page_has_blocks = bool(parser.blocks)
    results: list[dict[str, object]] = []
    for link in parser.links:
        context = _link_context(link, needle, page_has_blocks)
        if context is None:
            continue
        href, title = str(link["href"]), str(link["title"])
        url = urljoin(source_url, href)
        parsed = urlparse(url)
        if (
            parsed.scheme != "https"
            or (parsed.hostname or "").lower() not in allowed_hosts
            or parsed.username
            or parsed.password
            or parsed.port not in (None, 443)
            or not parsed.path.lower().endswith((".pdf", ".csv", ".xlsx"))
        ):
            continue
        results.append({
            "title": title or parsed.path.rsplit("/", 1)[-1],
            "document_url": url,
            "context": context[:600],
            "source_url": source_url,
            "retrieved_at": retrieved_at,
        })
    return list({row["document_url"]: row for row in results}.values())
