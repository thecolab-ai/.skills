"""Parsers for New Zealand Parliament member directory pages."""

from __future__ import annotations

import html
from html.parser import HTMLParser
import re
from urllib.parse import urljoin


CHROME_TAGS = frozenset({"header", "footer", "nav"})


class _ChromeStripper(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self._stack: list[str] = []
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lowered = tag.lower()
        if lowered in CHROME_TAGS:
            self._stack.append(lowered)
            return
        if not self._stack:
            raw = self.get_starttag_text()
            if raw:
                self._chunks.append(raw)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in CHROME_TAGS:
            return
        if not self._stack:
            raw = self.get_starttag_text()
            if raw:
                self._chunks.append(raw)

    def handle_endtag(self, tag: str) -> None:
        lowered = tag.lower()
        if lowered in CHROME_TAGS:
            for index in range(len(self._stack) - 1, -1, -1):
                if self._stack[index] == lowered:
                    del self._stack[index:]
                    break
            if not self._stack:
                self._chunks.append(" ")
            return
        if not self._stack:
            self._chunks.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if not self._stack:
            self._chunks.append(data)

    def handle_entityref(self, name: str) -> None:
        if not self._stack:
            self._chunks.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if not self._stack:
            self._chunks.append(f"&#{name};")


def _strip_chrome(page_html: str) -> str:
    stripper = _ChromeStripper()
    stripper.feed(page_html)
    stripper.close()
    return "".join(stripper._chunks)


def clean(value: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value)).split())


def matches_member_name(member_name: str, query: str) -> bool:
    needle = " ".join(query.casefold().split())
    if not needle:
        return False
    folded = " ".join(member_name.casefold().split())
    if needle in folded:
        return True
    if "," in folded:
        surname, given = [part.strip() for part in folded.split(",", 1)]
        if surname and given and needle in f"{given} {surname}":
            return True
    return False


def _tables(page_html: str) -> list[list[list[str]]]:
    parsed = []
    for table in re.findall(r"<table\b.*?</table>", page_html, re.S | re.I):
        rows = []
        for row in re.findall(r"<tr\b.*?</tr>", table, re.S | re.I):
            cells = [clean(cell) for cell in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", row, re.S | re.I)]
            if cells:
                rows.append(cells)
        if rows:
            parsed.append(rows)
    return parsed


def parse_members(page_html: str, source_url: str, retrieved_at: str) -> list[dict[str, str]]:
    for raw_table in re.findall(r"<table\b.*?</table>", page_html, re.S | re.I):
        raw_rows = re.findall(r"<tr\b.*?</tr>", raw_table, re.S | re.I)
        parsed_rows = [
            (
                raw_row,
                [clean(cell) for cell in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", raw_row, re.S | re.I)],
            )
            for raw_row in raw_rows
        ]
        parsed_rows = [(raw_row, cells) for raw_row, cells in parsed_rows if cells]
        if not parsed_rows:
            continue
        headers = [value.casefold() for value in parsed_rows[0][1]]
        if not {"party", "electorate"}.issubset(headers):
            continue
        name_index = next((index for index, value in enumerate(headers) if "surname" in value or value == "name"), 0)
        party_index, electorate_index = headers.index("party"), headers.index("electorate")
        output = []
        for raw_row, row in parsed_rows[1:]:
            if max(name_index, party_index, electorate_index) >= len(row):
                continue
            link_match = re.search(r'<a\b[^>]*href="([^"]*/members-of-parliament/[^"]+)"', raw_row, re.I)
            profile_url = urljoin(source_url, html.unescape(link_match.group(1))) if link_match else source_url
            output.append(
                {
                    "name": row[name_index],
                    "party": row[party_index],
                    "electorate": row[electorate_index],
                    "member_type": "list" if row[electorate_index].casefold() == "list" else "electorate",
                    "record_status": "current",
                    "source_url": profile_url,
                    "retrieved_at": retrieved_at,
                }
            )
        if output:
            return output
    raise ValueError("Parliament member directory contained no member table")


def parse_profile(page_html: str, source_url: str, retrieved_at: str) -> dict[str, object]:
    title = re.search(r"<h1\b[^>]*>(.*?)</h1>", page_html, re.S | re.I)
    published = re.search(r"Published date:\s*(?:<[^>]+>\s*)*([^<\n]+)", page_html, re.I)
    if not title:
        raise ValueError("Parliament member profile is missing its title")
    current_match = re.search(
        r"<h([23])\b[^>]*>(?:<[^>]+>|\s)*Current Roles(?:\s|</[^>]+>)*</h\1>(.*?)(?=<h[23]\b|$)",
        page_html,
        re.S | re.I,
    )
    roles = []
    if current_match:
        for table in _tables(current_match.group(2)):
            headers = [value.casefold() for value in table[0]]
            if "role" not in headers or len(headers) < 2:
                continue
            subject_header = table[0][0]
            for row in table[1:]:
                if len(row) < 2:
                    continue
                roles.append(
                    {
                        "kind": subject_header,
                        "subject": row[0],
                        "role": row[1],
                        "start": row[2] if len(row) > 2 else None,
                        "end": row[3] if len(row) > 3 and row[3] else None,
                    }
                )
    email_scope = _strip_chrome(page_html)
    emails = sorted(set(re.findall(r"[A-Z0-9._%+-]+@parliament\.govt\.nz", email_scope, re.I)))
    return {
        "name": clean(title.group(1)),
        "published_date": clean(published.group(1)) if published else None,
        "current_roles": roles,
        "record_status": "current",
        "official_parliament_emails": emails,
        "source_url": source_url,
        "retrieved_at": retrieved_at,
    }
