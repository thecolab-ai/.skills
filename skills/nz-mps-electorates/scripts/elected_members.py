"""Parse the Electoral Commission's successful-candidates page for the 2026 General Election."""
from __future__ import annotations

import re
import unicodedata
from html import unescape

SOURCE = "https://www.electionresults.govt.nz/electionresults_2026/successful-candidates.html"
ELECTION = "2026 General Election, 7 November 2026"
ELECTORATES = 71
PARTY_ALIASES = {"nz first": "new zealand first", "nzf": "new zealand first", "greens": "green", "maori party": "te pati maori"}


class ChallengePage(Exception):
    """The site answered with an access challenge instead of the list."""


def text(value: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", value)).split())


def fold(value: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain).split())


def matches_member_name(member_name: str, query: str) -> bool:
    """True when every word of the query is in the name, in either order and with or without macrons."""
    words = set(fold(query).split()) - {"rt", "hon", "dr", "sir", "dame", "mr", "mrs", "ms", "miss", "mp"}  # the list has no titles
    return bool(words) and words <= set(fold(member_name).split())


def parse_members(html: str, retrieved_at: str) -> tuple[list[dict[str, str]], str]:
    """Return every elected member and the page's status line; fail unless the list is whole."""
    table = re.search(r'<table id="successful_candidates_table">.*?</table>', html, re.S)
    if not table:
        # Normal pages also carry the site's challenge script, so judge by the missing table first.
        if re.search(r"<title>\s*Just a moment|cf-chl-|Attention Required", html, re.I):
            raise ChallengePage()
        raise ValueError("the successful-candidates page has no member table")
    if not re.search(r"<h2[^>]*>\s*2026 General Election - Official Result\s*</h2>", html):
        raise ValueError("the successful-candidates page is not marked as the 2026 official result")
    if [text(cell) for cell in re.findall(r"<th\b[^>]*>(.*?)</th>", table.group(0), re.S)] != ["Candidate", "Seat"]:
        raise ValueError("the successful-candidates table columns changed")
    note = re.search(r"These numbers were updated on [^.<]+\.", html)
    members, party = [], None
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table.group(0), re.S):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        if not cells:
            continue
        name, seat = text(cells[0]), text(cells[-1])
        if "<h3" in cells[0]:
            party = name
            continue
        electorate = re.fullmatch(r"(.+) Electorate", seat)
        if len(cells) != 2 or not party or "," not in name or not (electorate or seat == "List Seat"):
            raise ValueError(f"unrecognised successful-candidates row: {name!r}, {seat!r}")
        members.append({
            "name": name, "party": party, "electorate": electorate.group(1) if electorate else "List",
            "member_type": "electorate" if electorate else "list", "record_status": "as elected", "election": ELECTION,
            "source_url": SOURCE, "retrieved_at": retrieved_at,
        })
    seats = [member["electorate"] for member in members if member["member_type"] == "electorate"]
    if len(seats) != ELECTORATES or len(set(seats)) != ELECTORATES or len(members) < 120:
        raise ValueError(f"the successful-candidates list is incomplete: {len(members)} members, {len(set(seats))} of {ELECTORATES} electorates")
    return members, text(note.group(0)) if note else "The page gives no update date."


def find_party(members: list[dict[str, str]], query: str) -> list[dict[str, str]]:
    wanted = PARTY_ALIASES.get(fold(query), fold(query))
    return [member for member in members if wanted and re.search(rf"\b{re.escape(wanted)}\b", fold(member["party"]))]


def find_electorate(members: list[dict[str, str]], query: str) -> list[dict[str, str]]:
    wanted = fold(query).removesuffix(" electorate")
    exact = [member for member in members if fold(member["electorate"]) == wanted]
    return exact or [member for member in members if wanted and member["member_type"] == "electorate" and wanted in fold(member["electorate"])]
