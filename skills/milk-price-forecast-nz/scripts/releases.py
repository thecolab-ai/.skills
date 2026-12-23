#!/usr/bin/env python3
"""Read forecast Farmgate Milk Price figures from the wording of a Fonterra media release.

Wording varies, so every figure is returned with the sentences it came from.
A figure is left out when the sentences do not settle it.
"""
from __future__ import annotations

import html
import re
from datetime import datetime

MONEY = r"(?:NZD?\s*)?\$\s*(\d{1,2}(?:\.\d{1,2})?)(?!\d|,\d|\.\d|\s*(?:million|billion|m\b))(?:\s*per kgMS)?"
RANGE = rf"{MONEY}\s*(?:-|–|—|to)\s*(?:(?:NZD?\s*)?\$\s*)?(\d{{1,2}}(?:\.\d{{1,2}})?)(?!\d|\s*(?:cents|%))(?:\s*per kgMS)?"
VALUE = rf"(?:{RANGE}|{MONEY})"
MID = r"mid-?point"


class ReleaseError(ValueError):
    pass


def season_name(start: int) -> str:
    return f"{start}/{(start + 1) % 100:02d}"


def content(page: str) -> dict:
    """Headline, date and body lines, without menus or the list of related releases."""
    date = re.search(r'name="published_at"[^>]*content="(\d{4}-\d{2}-\d{2})', page)
    title = re.search(r'property="og:title" content="([^"]*)"', page)
    start = page.find("newDawnArticleHeader__content")
    if not date or not title or start < 0:
        raise ReleaseError("the release page has no date, headline or article text")
    ends = [i for i in (page.find(m, start) for m in ('class="fonterraRelatedStories', "<footer", "</body>")) if i > 0]
    body = re.sub(r"<(script|style).*?</\1>", "", page[start:min(ends, default=len(page))], flags=re.S)
    body = re.sub(r"<(?:/p|/li|/h\d|br|/td|/tr)\b[^>]*>", "\n", body)
    lines = [" ".join(line.split()) for line in html.unescape(re.sub(r"<[^>]+>", " ", body)).split("\n")]
    return {"published": date[1], "title": " ".join(html.unescape(title[1]).split()), "lines": [line for line in lines if line]}


def related(page: str) -> dict:
    """The five newest releases shown beside each article: {slug: date}."""
    out = {}
    start = page.find('class="fonterraRelatedStories')
    for tile in page[start:].split("fonterraRelatedStories__tile\"")[1:] if start > 0 else []:
        link = re.search(r"/nz/en/our-stories/media/([A-Za-z0-9_-]+)\.html", tile)
        day = re.search(r">\s*(\d{2} [A-Z][a-z]+ \d{4})\s*<", tile)
        if link and day:
            out[link[1]] = datetime.strptime(day[1], "%d %B %Y").date().isoformat()
    return out


def sentences(lines: list) -> list:
    return [s for line in lines for s in re.split(r"(?<=[.!?”\"])\s+(?=[A-Z“\"])", line)]


def seasons_in(text: str) -> set:
    found = {int(a) for a, b in re.findall(r"\b(20\d{2})/(\d{2})\b", text) if (int(a) + 1) % 100 == int(b)}
    # "FY27 forecast Farmgate Milk Price" is the 2026/27 season.
    return found | {1999 + int(y) for y in re.findall(r"\bFY(\d{2}) (?:season )?forecast Farmgate", text)}


def newest(text: str) -> tuple:
    """Split off the figures a sentence says it is moving away from. Return (what is left, what was removed)."""
    removed: list = []

    def drop(keep: str):
        def replace(match) -> str:
            removed.append(re.sub(r"\s*to\s*$", "", match[0]))
            return keep
        return replace

    value = rf"{VALUE}(?:,? with (?:a|an) (?:new )?{MID} of {MONEY})?"
    text = re.sub(rf"\bfrom\s+{value}\s*,?\s*to\s+(?={VALUE})", drop("to "), text)
    text = re.sub(rf"\bof\s+{RANGE}\s*to\s+(?={RANGE})", drop("to "), text)
    text = re.sub(rf",?\s*(?:\b(?:up|down)\s+)?\bfrom\s+(?:the opening forecast of\s+)?{VALUE}(?: with an? (?:new )?{MID} of {MONEY})?", drop(""), text)
    return text, removed


def figures(text: str) -> tuple:
    ranges = {(number(a), number(b)) for a, b in re.findall(RANGE, text)}
    singles = {number(v) for v in re.findall(MONEY, re.sub(RANGE, "", text))}
    return {r for r in ranges if 3 <= r[0] < r[1] <= 20}, {v for v in singles if 3 <= v <= 20}


def current_season(published: str) -> int:
    """Seasons run from June to May."""
    year, month = int(published[:4]), int(published[5:7])
    return year if month >= 6 else year - 1


def number(value: str) -> float:
    return float(value)


def unread(release: dict, season: int, nothing_read: bool) -> bool:
    """Does a release that gave no figure for this season hold a price that may belong to it?"""
    for text in [release["title"], *sentences(release["lines"])]:
        named = seasons_in(text)
        if re.search(rf"milk price|forecast range|{MID}", text, re.I) and not re.search("organic", text, re.I) and any(figures(text)):
            if season in named or (nothing_read and not named):
                return True
    return False


def read_release(release: dict) -> dict:
    """Return {season start year: {kind, midpoint, low, high, quotes}} for the conventional milk price."""
    return read_all(release)[0]


def read_all(release: dict) -> tuple:
    """The figures by season, and the new sentences whose figure could belong to either open season."""
    allowed = r"Milk Price|\bmid-?point\b|forecast range|\brange\b|(?:revised|new) forecast"
    everything = sentences(release["lines"])
    title_seasons = seasons_in(release["title"])
    mentioned = set().union(*(seasons_in(s) for s in [release["title"], *everything] if re.search("Milk Price|forecast", s, re.I)))
    found: dict = {}
    loose: list = []
    last = None
    current = current_season(release["published"])
    changeover = 6 <= int(release["published"][5:7]) <= 9  # last season's final price and this season's forecast overlap
    for sentence in everything:
        if "$" not in sentence or not re.search(allowed, sentence, re.I):
            named = seasons_in(sentence)
            last = named.pop() if len(named) == 1 and re.search("milk price", sentence, re.I) and not re.search("organic", sentence, re.I) else last
            continue
        if re.search(r"organic|decade|billion|US\$|started with|started the season|advance (?:payment )?rate (?!of)|share backed|cash payout|total pay-?out|manufacturing cost|highest|above \$", sentence, re.I):
            continue
        named, basis = seasons_in(sentence), "named in the release"
        kind = "final" if re.search(r"\bfinal\b", sentence, re.I) else "forecast"
        # During changeover, a season named for a final price cannot establish the season of an unnamed forecast.
        open_forecast = changeover and kind == "forecast"
        if len(named) > 1:
            continue
        if named:
            season = named.pop()
        elif re.search(r"\bopening forecast\b", sentence, re.I) and release["published"][5:7] == "05":
            season, basis = current + 1, "worked out from the release date"
        elif re.search(r"\b(?:current|this) season\b", sentence, re.I):
            season = current
        elif re.search(r"\bnext season\b", sentence, re.I):
            season = current + 1
        elif last is not None and (not open_forecast or (last == current and (last, "final") not in found)):
            season = last
        elif mentioned == {current} or (not open_forecast and len(mentioned) == 1 and mentioned <= title_seasons):
            season = next(iter(mentioned))
        elif not changeover:
            # From October to May only one season's forecast is open, apart from the opening forecast, which is always named.
            season, basis = current, "worked out from the release date"
        else:
            loose.append(sentence)
            continue
        last = season
        text, removed = newest(re.sub(rf"advance (?:payment )?rate of {MONEY}", "", sentence))
        ranges, singles = figures(text)
        if not ranges and not singles:
            continue
        entry = found.setdefault((season, kind), {"previous": set(), "singles": set(), "ranges": set(), "quotes": [], "basis": basis})
        entry["ranges"] |= ranges
        entry["singles"] |= singles
        entry["quotes"].append(sentence)
        for piece in removed:
            entry["previous"] |= set().union(*figures(piece))
    out: dict = {}
    for (season, kind), entry in found.items():
        if kind == "forecast" and (season, "final") in found:
            continue
        low, high = next(iter(entry["ranges"])) if len(entry["ranges"]) == 1 else (None, None)
        middle = next(iter(entry["singles"])) if len(entry["singles"]) == 1 else None
        unclear = len(entry["ranges"]) > 1 or len(entry["singles"]) > 1 or (middle is None and low is None)
        if middle is not None and low is not None and not low <= middle <= high:
            low = high = middle = None
            unclear = True
        if kind == "final":
            low = high = None
        out.setdefault(season, []).append({"kind": kind, "midpoint": middle, "low": low, "high": high, "season_basis": entry["basis"], "quotes": entry["quotes"],
                                           "moved_from": sorted(entry["previous"], key=str),
                                           "unclear": unclear})
    return out, [s for s in loose if any(figures(newest(s)[0]))]
