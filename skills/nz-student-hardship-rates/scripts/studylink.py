#!/usr/bin/env python3
"""Read StudyLink web pages: fetching, page structure and the command-line envelope."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402
import source_failures  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

HOST = "www.studylink.govt.nz"
BASE = "https://www.studylink.govt.nz"
PUBLISHER = "StudyLink, Ministry of Social Development"
LICENCE = "CC BY 4.0 International, attribute the Ministry of Social Development"
SKIPPED_CLASSES = {"android-banner", "related-pages", "online-services", "sr-only", "browse", "bookmarks",
                   "links"}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
BREAKS = {"p", "div", "section", "blockquote", "ul", "ol", "table", "hr", "dl", "dt", "dd", "main"}


class SourceError(Exception):
    """A failure with the exit code of docs/contracts.md."""

    def __init__(self, code: int, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


def clean(text: str) -> str:
    return " ".join(text.replace("\ufeff", "").replace("\u200b", "").split())


def plain(text: str) -> str:
    """For comparing: one kind of apostrophe and dash, no case."""
    return clean(text).replace("\u2019", "'").replace("\u2018", "'").replace("\u2013", "-").casefold()


class _Reader(HTMLParser):
    """Turns <main> into headings, paragraphs, list items and tables, in order."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[dict] = []
        self.meta: dict[str, str] = {}
        self.dates: list[str] = []
        self.summary = ""
        self.inside = self.finished = False
        self.skip: list[str] = []
        self.buffer: list[str] = []
        self.heading: str | None = None
        self.special: str | None = None
        self.items: list[str] = []
        self.table: list[list[str]] | None = None
        self.in_cell = False

    def flush(self) -> None:
        text, self.buffer = clean("".join(self.buffer)), []
        if not text:
            return
        if self.special == "date":
            self.dates.append(text)
        elif self.special == "summary":
            self.summary = text
        elif self.heading:
            self.blocks.append({"kind": "heading", "level": int(self.heading[1]), "text": text})
        elif self.items:
            self.blocks.append({"kind": "item", "level": len(self.items), "text": text})
        else:
            self.blocks.append({"kind": "text", "text": text})

    def handle_starttag(self, tag, attrs):
        values = {name: value or "" for name, value in attrs}
        if tag == "meta" and values.get("name"):
            self.meta[values["name"].lower()] = values.get("content", "")
        if tag == "main":
            self.inside = True
        if not self.inside:
            return
        if self.skip:
            if tag == self.skip[0]:
                self.skip.append(tag)
            return
        classes = values.get("class", "").split()
        if tag in {"script", "style", "svg", "noscript"} or SKIPPED_CLASSES & set(classes):
            self.skip = [tag]
            return
        if self.table is not None:
            if tag == "table":
                raise SourceError(6, "a StudyLink table now holds another table")
            if tag == "tr":
                self.table.append([])
            elif tag in {"td", "th"}:
                if not self.table:
                    raise SourceError(6, "a StudyLink table cell stands outside any row")
                self.buffer, self.in_cell = [], True
            elif tag in BREAKS or tag in HEADINGS or tag in {"br", "li"}:
                self.buffer.append(" ")
            return
        if tag in BREAKS or tag in HEADINGS or tag == "li":
            self.flush()
        if tag in HEADINGS:
            self.heading = tag
        elif tag == "p" and {"date", "summary"} & set(classes):
            self.special = "date" if "date" in classes else "summary"
        elif tag == "li":
            self.items.append(tag)
        elif tag == "table":
            self.table = []
        elif tag == "br":
            self.buffer.append(" ")

    def handle_endtag(self, tag):
        if not self.inside:
            return
        if self.skip:
            if tag == self.skip[0]:
                self.skip.pop()
            return
        if tag == "main":
            if self.table is not None:
                raise SourceError(6, "a StudyLink table is cut off")
            self.flush()
            self.inside, self.finished = False, True
        elif self.table is not None:
            if tag in {"td", "th"} and self.in_cell:
                self.table[-1].append(clean("".join(self.buffer)))
                self.buffer, self.in_cell = [], False
            elif tag == "table":
                self.blocks.append({"kind": "table", "rows": [row for row in self.table if row]})
                self.table, self.buffer = None, []
        elif tag in BREAKS or tag in HEADINGS or tag == "li":
            self.flush()
            if tag in HEADINGS:
                self.heading = None
            elif tag == "p":
                self.special = None
            elif tag == "li" and self.items:
                self.items.pop()

    def handle_data(self, data):
        if self.inside and not self.skip and (self.table is None or self.in_cell):
            self.buffer.append(data)


class Page:
    """One StudyLink page: title, dates and the text in reading order."""

    def __init__(self, url: str, markup: str):
        self.url = url
        self.markup = markup
        reader = _Reader()
        reader.feed(markup)
        reader.close()
        if not reader.finished or "</html>" not in markup[-2000:].lower():
            raise SourceError(6, f"{url} is cut off or no longer has a main section")
        titles = [b["text"] for b in reader.blocks if b["kind"] == "heading" and b["level"] == 1]
        if len(titles) != 1:
            raise SourceError(6, f"{url} has {len(titles)} page titles where one was expected")
        self.title = titles[0]
        self.summary = reader.summary
        self.published = _printed_date(reader.dates[0]) if reader.dates else None
        self.modified = _iso_date(reader.meta.get("dc.date.modified", ""))
        self.sections = _sections(reader.blocks)

    def section(self, name: str) -> dict | None:
        """The first section whose last heading is this one."""
        return next((s for s in self.sections if s["path"] and plain(s["path"][-1]) == plain(name)), None)

    def lines(self):
        """Every line of the page with the section it stands in."""
        if self.summary:
            yield "", self.summary
        for section in self.sections:
            for line in section["lines"]:
                yield " > ".join(section["path"]), line


def _iso_date(text: str) -> str | None:
    try:
        return date.fromisoformat(text.strip()).isoformat()
    except ValueError:
        return None


def _printed_date(text: str) -> str | None:
    try:
        return datetime.strptime(text.strip(" ."), "%d %B %Y").date().isoformat()
    except ValueError:
        return None


def _sections(blocks: list[dict]) -> list[dict]:
    sections = [{"path": [], "lines": [], "tables": []}]
    trail: list[tuple[int, str]] = []
    for block in blocks:
        if block["kind"] == "heading":
            if block["level"] == 1:
                continue
            trail = [entry for entry in trail if entry[0] < block["level"]] + [(block["level"], block["text"])]
            sections.append({"path": [text for _, text in trail], "lines": [], "tables": []})
        elif block["kind"] == "table":
            sections[-1]["tables"].append(block["rows"])
        elif block["kind"] == "item":
            sections[-1]["lines"].append("  " * (block["level"] - 1) + "- " + block["text"])
        else:
            sections[-1]["lines"].append(block["text"])
    return [s for s in sections if s["lines"] or s["tables"] or s["path"]]


def fetch(path: str, *, within: str | None = None) -> Page:
    """One page. `within` allows a redirect that stays under that path, as moved news items do."""
    url = BASE + path
    try:
        body, _kind, final = nzfetch.fetch_bytes(url, timeout=20, max_bytes=3_000_000, allowed_hosts={HOST},
                                                 expect_json=False, same_page=within is None)
    except nzfetch.WrongPage as exc:
        raise SourceError(6, f"StudyLink now sends {url} to another page: {exc}") from exc
    except nzfetch.Blocked as exc:
        raise SourceError(4, f"network error: blocked: {nzfetch.error_text(exc)}", exc.retry_after) from exc
    except nzfetch.FetchError as exc:
        if exc.status == 400 and _refused(exc):
            raise SourceError(4, f"network error: blocked: the StudyLink firewall refused {url} "
                                 "(it does this now and then; try again later)", exc.retry_after) from exc
        code = 6 if exc.status in (404, 410) else 5
        raise SourceError(code, f"network error: {nzfetch.error_text(exc)}", exc.retry_after) from exc
    markup = body.decode("utf-8", "replace")
    if "<title>Request Rejected</title>" in markup:
        raise SourceError(4, f"network error: blocked: the StudyLink firewall refused {url}")
    where = urlsplit(final)
    if within is not None and not (where.path.startswith(within) and where.path.endswith(".html")):
        raise SourceError(6, f"StudyLink now sends {url} to {final}")
    return Page(BASE + where.path if within else url, markup)


def _refused(exc: nzfetch.FetchError) -> bool:
    try:
        return b"Request Rejected" in nzfetch.error_reply(exc)
    except Exception:  # the refusal page itself was cut off
        return False


def today() -> date:
    return nztime.now().date()


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise SourceError(2, message)


def rule_sections(page: Page, find: str | None = None) -> list[dict]:
    """The wording of a page, section by section, or only the sections that mention a phrase."""
    def searchable(text: str) -> str:
        return unicodedata.normalize("NFD", plain(text)).replace("\u0304", "")

    found = []
    opening = [page.summary] if page.summary else []
    for section in [{"path": [], "lines": opening, "tables": []}, *page.sections]:
        if not section["lines"] and not section["tables"]:
            continue
        words = [*section["path"], *section["lines"], *(cell for t in section["tables"] for row in t for cell in row)]
        if find and not any(searchable(find) in searchable(word) for word in words):
            continue
        entry = {"page": page.title, "section": " > ".join(section["path"]) or None, "text": section["lines"]}
        if section["tables"]:
            entry["tables"] = section["tables"]
        found.append({**entry, "source_url": page.url, "page_modified": page.modified})
    return found


class Gather:
    """Fetches the pages of one answer and remembers which could not be read."""

    def __init__(self) -> None:
        self.pages: dict[str, Page] = {}
        self.failures: list[tuple[str, SourceError]] = []

    def get(self, path: str, **options) -> Page | None:
        if path not in self.pages and not any(name == BASE + path for name, _ in self.failures):
            try:
                self.pages[path] = fetch(path, **options)
            except SourceError as exc:
                self.failures.append((BASE + path, exc))
        return self.pages.get(path)

    def report(self) -> list[dict]:
        return [{"source_url": url, **source_failures.describe(exc)} for url, exc in self.failures]

    def stop(self) -> None:
        code, message, wait = source_failures.combine(self.failures)
        raise SourceError(code, message, wait)


def run(argv, parser: ArgumentParser, answer, show, source_url: str) -> int:
    """Run one command. `answer(args)` returns (results, extra meta) and `show` prints them."""
    argv = sys.argv[1:] if argv is None else list(argv)
    as_json = "--json" in argv
    meta = {**provenance(source_url, PUBLISHER, licence=LICENCE), "timezone": "Pacific/Auckland"}
    try:
        args = cli_args.parse(parser, argv)
        results, extra = answer(args)
    except SourceError as exc:
        if as_json:
            print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after),
                             indent=2, ensure_ascii=False))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return exc.code
    meta.update(extra)
    meta["retrieved_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    if as_json:
        print(json.dumps(result_envelope(results, meta), indent=2, ensure_ascii=False))
        return 0
    show(args, results, meta)
    for failure in meta.get("unavailable", []):
        print(f"NOT READ: {failure['source_url']}: {failure['error']}")
    for item in meta.get("missing", []):
        print(f"NOT FOUND ON THE PAGE: {item}")
    for warning in meta.get("warnings", []):
        print(f"Note: {warning}")
    print(f"Source: {meta['source_url']}")
    print(f"{PUBLISHER} ({LICENCE}). Retrieved {meta['retrieved_at']}"
          + (f". Newest page change {meta['latest_data']}" if meta.get("latest_data") else ""))
    return 0


def show_sections(results: list[dict]) -> None:
    for entry in results:
        print(f"\n[{entry['page']}] {entry['section'] or 'Introduction'} (page last changed {entry['page_modified']})")
        for line in entry["text"]:
            print(line)
        for table in entry.get("tables", []):
            for row in table:
                print(" | ".join(row))
    print()
