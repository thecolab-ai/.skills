#!/usr/bin/env python3
"""Find 2026 NZ Ice Cream & Gelato Awards trophies and medals."""
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "nzicecreamandgelato.co.nz"
SOURCE = "https://" + HOST + "/awards-2026"
OWNER = "NZ Ice Cream Association"
NOTE = ("Historical 2026 results. Partial coverage: the introduction reports 79 gold medals but "
        "the medal list has 77 named gold rows. A missing entry cannot rule out an award. Update date unknown.")
TROPHIES = {"supreme": 2, "champion": 17}
# Gold, silver, bronze entry counts. None means no heading, zero requires an explicit no-award line.
MEDALS = ("gold", "silver", "bronze")
CATEGORIES = [
    (10, 13, 9), (1, 5, 3), (1, 1, 0), (4, 4, 0), (14, 9, 6), (2, 3, 3), (2, 0, 1),
    (19, 16, 6), (3, 1, 3), (4, 0, 1), (3, 5, 1), (9, 10, 10), (3, 2, 5),
    (None, None, 1), (2, 1, None),
]


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def key(text):
    return plain(text)


def paragraphs(section):
    lines = re.findall(r"<p\b[^>]*>(.*?)</p>", section, re.S)
    if len(lines) != section.count("</p>") or len(lines) != len(re.findall(r"<p\b", section)):
        raise ValueError("Malformed results section")
    return [line for line in lines if clean(line)]


def parse(page):
    page = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    if ("</html>" not in page or "\ufffd" in page or "79 gold medals awarded" not in clean(page)
            or re.search(r'rel="next"|>Load more<', page, re.I)):
        raise ValueError("Incomplete or changed results page")
    empty_page.no_next_page(page)
    parts = re.split(r"<h[24]\b[^>]*>(.*?)</h[24]>", page, flags=re.S)
    headings = [clean(h) for h in parts[1::2]]
    if headings != ["2026 NZ Ice Cream & Gelato Awards", "TROPHY WINNERS 2026", "SUPREME CHAMPIONS",
                    "CATEGORY CHAMPIONS", "MEDAL WINNERS 2026", "NZ Ice Cream Association"]:
        raise ValueError("Changed trophy or medal headings")
    rows = []
    for award, section in zip(TROPHIES, parts[6:10:2], strict=True):
        lines = paragraphs(section)
        if len(lines) != TROPHIES[award]:
            raise ValueError("Trophy count changed")
        for line in lines:
            entry, title = [clean(x) for x in re.split(r"<br\s*/?>", line) if clean(x)]
            if not title.rstrip(":").endswith("Champion") or ("Supreme" in title) != (award == "supreme"):
                raise ValueError("Unexpected champion title")
            rows.append(dict(award=award, category=title, entry=entry))

    lines = [clean(x) for x in paragraphs(parts[10])]
    end, = [i for i, line in enumerate(lines) if line.startswith("Thanks to the partners")]
    stream = iter(lines[:end])

    def take():
        line = next(stream, None)
        if not line:
            raise ValueError("Truncated medal list")
        return line

    for counts in CATEGORIES:
        title = take()
        if not title.isupper():
            raise ValueError("Missing medal category")
        for medal, count in zip(MEDALS, counts, strict=True):
            if count is None:
                continue
            if take().lower() not in (medal + " medal", medal + " medals"):
                raise ValueError(f"Changed medal section in {title}")
            if count == 0 and take().lower() != f"no {medal} medals awarded":
                raise ValueError("Expected explicit no-award note")
            for _ in range(count):
                entry = take()
                if entry.isupper() or re.search(r"\bmedals?\b", entry, re.I):
                    raise ValueError("Expected a medal entry")
                rows.append(dict(award=medal, category=title, entry=entry))
    if next(stream, None) or len({tuple(row.values()) for row in rows}) != len(rows):
        raise ValueError("Extra or repeated results")
    return rows


def fetch():
    return parse(nzfetch.fetch_text(SOURCE, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000, same_page=True))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--award", choices=["supreme", "champion", *MEDALS])
    parser.add_argument("--search", help="part of maker or flavour")
    parser.add_argument("--category", help="part of award category")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(SOURCE, OWNER, latest_data="2026")

    try:
        args = parser.parse_args(argv)
        for text in (args.search, args.category):
            if text is not None and not key(text.strip()):
                raise InputError("Supply non-empty search terms")
        term = key((args.search or "").strip())
        category = key((args.category or "").strip())
        all_rows = fetch()
        rows = [r for r in all_rows if (not args.award or r["award"] == args.award)
                and category in key(r["category"] or "")
                and term in key(r["entry"])]
        if not rows:
            raise InputError("No matching listing. " + NOTE)
        return result_envelope(rows, dict(meta(), total=len(rows), listed=len(all_rows), paging_complete=True,
                                          note=NOTE, updated_at=None, partial=True))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify 2026 awards: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], SOURCE, file=sys.stderr)
    else:
        info = data["meta"]
        print(OWNER, f"{info['total']} of {info['listed']} listings")
        print(NOTE)
        for row in data["results"]:
            print(row["award"], row["entry"], row["category"],
                  sep=" | ")
        print(SOURCE, "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
