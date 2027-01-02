"""Fetching, HTML, CSV, matching and output helpers for this skill (stdlib only)."""
from __future__ import annotations

import argparse
import csv
from datetime import date, datetime
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

TIMEOUT = 20
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
BLOCK = {"p", "div", "li", "ul", "ol", "tr", "td", "th", "table", "caption", "h1", "h2", "h3", "h4", "h5", "h6", "br",
         "dt", "dd", "dl", "section", "article", "summary", "details", "figure", "footer"}
HIDDEN = {"script", "style", "template", "noscript", "svg"}


class Invalid(ValueError):
    """The question cannot be asked as put: exit 2."""


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message):
        raise Invalid(message)


def plain(text) -> str:
    """Text for comparing only: case, macrons, quotes, dashes, commas and odd spaces no longer matter."""
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036]", "", text)
    return " ".join(re.sub("[^\\w&+.%$/]", " ", text).casefold().split())


def tidy(text) -> str:
    return " ".join(re.sub("[\u200b-\u200f\u2060\ufeff\u00ad]", "", str(text or "")).split())


# --- HTML -----------------------------------------------------------------------------------------


class Node:
    def __init__(self, tag, attrs=(), parent=None):
        self.tag, self.attrs, self.parent, self.children = tag, {k: v or "" for k, v in attrs}, parent, []

    def walk(self):
        for child in self.children:
            yield child
            if isinstance(child, Node):
                yield from child.walk()

    def all(self, *tags, cls=None):
        return [n for n in self.walk() if isinstance(n, Node) and (not tags or n.tag in tags)
                and (cls is None or cls in n.attrs.get("class", "").split())]

    def first(self, *tags, cls=None):
        found = self.all(*tags, cls=cls)
        return found[0] if found else None

    def raw(self) -> str:
        if self.tag in HIDDEN or self.attrs.get("aria-hidden") == "true":
            return ""
        pad = " " if self.tag in BLOCK else ""
        return pad + "".join(c if isinstance(c, str) else c.raw() for c in self.children) + pad

    def text(self) -> str:
        return tidy(self.raw())


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = self.here = Node("#root")

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.here)
        self.here.children.append(node)
        if tag not in VOID:
            self.here = node

    def handle_startendtag(self, tag, attrs):
        self.here.children.append(Node(tag, attrs, self.here))

    def handle_endtag(self, tag):
        node = self.here
        while node is not self.root and node.tag != tag:
            node = node.parent
        if node is not self.root:
            self.here = node.parent

    def handle_data(self, data):
        self.here.children.append(data)


def html_tree(markup: str) -> Node:
    tree = _Tree()
    tree.feed(markup)
    tree.close()
    return tree.root


def grid(table: Node) -> list[list[str]]:
    """Every row of a table as text, with merged cells repeated in each place they cover."""
    rows, held = [], {}
    for line in (n for n in table.all("tr")):
        row, col = [], 0
        cells = [c for c in line.children if isinstance(c, Node) and c.tag in ("td", "th")]
        while cells or col in held:
            if col in held:
                left, text = held.pop(col)
                row.append(text)
                if left > 1:
                    held[col] = (left - 1, text)
                col += 1
                continue
            cell = cells.pop(0)
            text = cell.text()
            wide, deep = (int(cell.attrs.get(k) or 1) if (cell.attrs.get(k) or "1").isdigit() else 1 for k in ("colspan", "rowspan"))
            for _ in range(max(1, wide)):
                row.append(text)
                if deep > 1:
                    held[col] = (deep - 1, text)
                col += 1
        rows.append(row)
    return rows


# --- fetching and values --------------------------------------------------------------------------


def fetch(url: str, host: str, *, most: int = 3_000_000) -> bytes:
    """One bounded read that must stay on the declared host and the asked-for page."""
    body, _, _ = nzfetch.fetch_bytes(url, allowed_hosts={host}, same_page=True, timeout=TIMEOUT, max_bytes=most,
                                     expect_json=False)
    if not body:
        raise ValueError(f"Empty reply from {url}")
    return body


def fetch_page(url: str, host: str) -> str:
    page = fetch(url, host).decode("utf-8", "replace")
    if "</html>" not in page.lower():
        raise ValueError(f"The page at {url} was cut short.")
    return page


def fetch_csv(url: str, host: str) -> list[list[str]]:
    body = fetch(url, host, most=1_000_000)
    text = body.decode("utf-8-sig")
    if text.lstrip()[:1] == "<":
        raise ValueError(f"A web page came back instead of a CSV from {url}")
    return [[tidy(c) for c in row] for row in csv.reader(io.StringIO(text))]


def number(text: str):
    """A plain non-negative number as printed (thousands commas allowed), or ValueError."""
    text = tidy(text)
    if not re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?", text):
        raise ValueError(f"not a number: {text!r}")
    text = text.replace(",", "")
    return float(text) if "." in text else int(text)


def long_date(text: str) -> date:
    return datetime.strptime(tidy(text), "%d %B %Y").date()


# --- answering ------------------------------------------------------------------------------------


def choose(value: str, options: dict[str, list[str]], what: str) -> str:
    """The one option whose key or alias equals the value once case, macrons and dashes are ignored."""
    wanted = plain(value)
    for key, names in options.items():
        if wanted and wanted in {plain(n) for n in (key, *names)}:
            return key
    raise Invalid(f"Unknown {what} {value!r}. Choose from: {', '.join(options)}.")


def finish(meta: dict, results: list, skipped: list[str], note: str, *, listed: int | None = None) -> list:
    """Say how much was found and what could not be read. Nothing found among unreadable records is not an answer."""
    if skipped and not results:
        raise ValueError(f"No readable record answers this. {len(skipped)} unreadable: " + " | ".join(skipped[:10]))
    meta.update(total=len(results), skipped=len(skipped), skipped_records=skipped, partial=bool(skipped))
    if listed is not None:
        meta["listed"] = listed
    meta["note"] = note + (f" PARTIAL: {len(skipped)} source records could not be read and are left out: "
                           + " | ".join(skipped[:10]) if skipped else "")
    return results


def run(argv, parser, answer, *, url, publisher, licence):
    """Run a command and return its envelope. `answer(args, meta)` fills meta in and returns the results."""
    meta = provenance(url, publisher, licence=licence)
    try:
        args = parser().parse_args(argv)
        for word in argv:
            if not word.strip() or re.fullmatch(r"--[a-z-]+=\s*", word):
                raise Invalid("An argument was given an empty value: give a value or leave it out.")
        results = answer(args, meta)
        meta["retrieved_at"] = provenance(url, publisher)["retrieved_at"]
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta, retry_after=exc.retry_after)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, LookupError) as exc:
        return error_envelope(6, f"The source has changed or could not be read: {exc}", meta)


def nz_clock(stamp: str) -> str:
    when = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(nztime.NZ)
    return when.strftime("%Y-%m-%d %H:%M ") + str(when.tzname())


def show(out: dict, line, as_json: bool) -> int:
    error, meta = out.get("error"), out["meta"]
    if as_json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        print(f"{meta['publisher']} | {meta['source_url']}")
        print(f"Data to: {meta.get('latest_data', 'not stated')} | {'page updated' if 'page_updated' in meta else 'published'}: "
              f"{meta.get('page_updated') or meta.get('published', 'not stated')} | retrieved {nz_clock(meta['retrieved_at'])}")
        if not out["results"]:
            print("No matching records.")
        for row in out["results"]:
            print(line(row))
        print(meta.get("note", ""))
        if meta.get("licence"):
            print(meta["licence"])
    return error["code"] if error else 0
