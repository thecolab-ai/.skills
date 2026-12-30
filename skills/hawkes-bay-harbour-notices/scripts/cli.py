#!/usr/bin/env python3
"""Canonical Python CLI for hawkes-bay-harbour-notices."""
from __future__ import annotations

import html
import argparse
import re
import unicodedata
from datetime import datetime
from html import unescape
from pathlib import Path
import json
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch  # noqa: E402

SOURCE_URL = "https://www.hbrc.govt.nz/services/harbourmaster/harbourmaster-directions/"
PUBLISHER = "Hawke’s Bay Regional Council"
LICENCE = "© Hawke’s Bay Regional Council. Personal, informational and non-commercial use only with acknowledgement."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


ROOT = "https://www.hbrc.govt.nz/"
PATH = "/services/harbourmaster/harbourmaster-directions/"
ZONE = "Pacific/Auckland"


def title(value):
    clean = " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())
    if not clean or clean.endswith(("...", "…")):
        raise ValueError("Missing or incomplete headline")
    return clean


def parse(page, today):
    # Only visible index text belongs in headlines and searchable excerpts.
    page = re.sub(r"<!--.*?-->|<(script|style)\b[^>]*>.*?</\1\s*>", "", page, flags=re.I | re.S)
    if (page.count("</html>") != 1 or page.count(f'<base href="{ROOT}">') != 1
            or re.search(r"""rel\s*=\s*['"]?next\b|pagination|\ufffd""", page, re.I)):
        raise ValueError("Incomplete, paginated or changed council index")
    documents, = re.findall(r'<h2>Harbourmaster directions</h2>\s*<ul class="docList">(.*?)</ul>', page, re.S)
    entries = re.findall(r'<li\b[^>]*>(.*?)</li>', documents, re.S)
    if documents.count("<li") != len(entries) or re.sub(r"<li\b[^>]*>.*?</li>", "", documents, flags=re.S).strip():
        raise ValueError("Missing or changed directions list")
    rows, skipped, seen = [], [], set()
    for pos, entry in enumerate(entries, 1):
        try:
            (path, label), = re.findall(r'<a href="([^"]+)"[^>]*>(.*?)</a>\s*\(PDF [^<]+\)', entry, re.S)
            if (not re.fullmatch(r"assets/Document-Library/Harbourmaster-directions/[a-zA-Z0-9_-]+\.pdf", path)
                    or entry.count("href=") != 1 or path in seen):
                raise ValueError("Unexpected direction link")
            rows.append(dict(kind="direction", title=title(label), url=ROOT + path, published=None))
            seen.add(path)
        except ValueError:
            name = unescape(re.sub(r"<[^>]*>", "", entry)).strip()
            skipped.append(f"Direction {pos} {name}".strip())
    _, news = page.split("Public notices and news</h2>")
    count, = re.findall(r'data-item-selector="\.newsitem" data-num-items="(\d+)"', news)
    cards = re.split(r'<div id="article([^"]*)" class="newsitem">', news)[1:]
    if int(count) * 2 != len(cards) or page.count('class="newsitem"') != int(count):
        raise ValueError("News card count differs from the council total")
    if not cards and (not entries or re.search(r"unavailable|unable to load|datestamp|/article/", news, re.I)):
        raise ValueError("Cannot verify the council index")
    for ident, card in zip(cards[::2], cards[1::2]):
        try:
            (headline, summary, stamp, path, caption), = re.findall(
                r'<h2>(.*?)</h2>\s*<p>(.*?)</p>\s*<p class="datestamp"><em>([^<]+)</em></p>\s*'
                r'<p><a class="button_default" href="([^"]+)" title="([^"]+)">Read more', card, re.S)
            published = datetime.strptime(stamp, "%d %B %Y").date()
            if (published > today or ident in seen or not ident.isdigit() or title(headline) != title(caption)
                    or not re.fullmatch(re.escape(PATH + "article/" + ident + "/") + "[a-z0-9-]+", path)):
                raise ValueError("Invalid publication date, duplicate ID or inconsistent article link")
            preview = " ".join(unescape(re.sub(r"<[^>]*>", " ", summary)).split())
            rows.append(dict(kind="news", title=title(headline), published=published.isoformat(),
                             summary=preview, url=ROOT.rstrip("/") + path))
            seen.add(ident)
        except ValueError:
            heading = re.search(r"<h2>([^<]+)</h2>", card)
            name = unescape(heading[1]).strip() if heading else ""
            skipped.append(f"Article {ident} {name}".strip())
    if not rows or (int(count) > 1 and not any(r["kind"] == "news" for r in rows)):
        raise ValueError("No readable council notices or unrecognised news layout")
    return rows, skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    match = parser.add_mutually_exclusive_group()
    match.add_argument("--search", help="fragment of a headline or its index summary")
    match.add_argument("--title", default=None, help="title fragment, ignoring case and macrons")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        value = args.title if args.search is None else args.search
        term = plain(value)
        if value is not None and not term:
            raise InputError("Supply a nonblank search fragment")
        body, _, final = nzfetch.fetch_bytes(SOURCE_URL, allowed_hosts={"www.hbrc.govt.nz"}, timeout=15)
        if final != SOURCE_URL:
            raise ValueError("Council index redirected")
        rows, skipped = parse(body.decode("utf-8"), datetime.now(NZ).date())
        missing = {"news", "direction"} - {r["kind"] for r in rows}
        selected = [r for r in rows if term in plain(r["title"])
                    or (args.search is not None and term in plain(r.get("summary")))]
        if not selected:
            if missing or skipped:
                raise ValueError("No verified match in partial index. Restrictions unknown.")
            raise InputError("No matching entry in this index. Restrictions unknown.")
        latest = max((r["published"] for r in selected if r["published"]), default=None)
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=latest)
        meta.update(time_zone=ZONE, total=len(rows), returned=len(selected), paging_complete=True,
                    partial=bool(missing or skipped), skipped=len(skipped), skipped_entries=skipped,
                    note="Index only. Dates are publication dates. Notices may be old. "
                         "Current restrictions, event times and navigability unknown.")
        if skipped:
            meta["note"] += f" Skipped {len(skipped)} unreadable or duplicate entries. " + " | ".join(skipped)
        if missing:
            section = "directions" if "direction" in missing else "news"
            meta["note"] += f" Partial index. The {section} section has no verified entries."
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({SOURCE_URL})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
    else:
        print(PUBLISHER, meta["returned"], "of", meta["total"], "headlines", ZONE)
        print(meta["note"])
        for row in selected:
            print(row["kind"], row["published"] or "date unknown", row["title"], row["url"], sep=" | ")
            if row.get("summary"):
                print("Index excerpt |", row["summary"])
        print(LICENCE, SOURCE_URL, "Retrieved " + meta["retrieved_at"], sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
