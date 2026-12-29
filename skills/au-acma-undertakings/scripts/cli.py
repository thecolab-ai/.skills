#!/usr/bin/env python3
"""Find accepted ACMA enforceable undertakings by listed name or Act."""
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

URL = "https://www.acma.gov.au/enforceable-undertakings-accepted"
OWNER = "Australian Communications and Media Authority"
LICENCE = "CC BY 4.0 with exceptions. Australian Communications and Media Authority © Commonwealth of Australia."
ACTS = {
    "Spam Act 2003", "Broadcasting Services Act 1992", "Telecommunications Act 1997",
    "Radiocommunications Act 1992",
    "Regulatory Powers (Standard Provisions) Act 2014 (for interactive gambling matters)",
}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def name_matches(term, label):
    # ACMA mixes joined brands, bracketed qualifiers and dotted company suffixes.
    def words(text):
        return " ".join(re.sub(r"[.,()]", " ", text).split())

    value = plain(label)
    if term in value or term in re.sub(r"[.,()]", "", value):
        return True
    query, listed = words(term), words(value)
    return query in listed or (" " in query and query.replace(" ", "") in listed.replace(" ", ""))


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", fragment)).split())


def suppressed(markup):
    return re.search(
        r"""<(?:del|strike|s)\b|<[^>]*\shidden(?=[\s=>])|aria-hidden\s*=\s*["']?true"""
        r"|display\s*:\s*none|visibility\s*:\s*hidden|text-decoration[^;>]*line-through",
        markup, re.I,
    )


def entry(act, item, modified):
    link = re.fullmatch(r'\s*<a\b[^>]*?\shref="([^"]+)"[^>]*>(.*?)</a>(.*)', item, re.S)
    if not link or item.count("</a>") != 1:
        raise ValueError("Missing or ambiguous publication")
    path, label, suffix = link.groups()
    name = clean(label)
    date = re.fullmatch(r"(?:(.+) )?([A-Za-z]+ \d{4})", clean(suffix))
    if not name or not re.fullmatch(r"/(?:node/\d+|publications/[\w/-]+)", path) or not date:
        raise ValueError("Unexpected entry")
    note, month = date.groups()
    listed = datetime.strptime(month, "%B %Y").date()
    if listed > modified.date():
        raise ValueError("Future month")
    return dict(name=name, act=act, listed_month=listed.isoformat()[:7],
                note=note, publication_url=urljoin(URL, path))


def parse(page, now):
    page = visible_html(page, keep_scripts=True, retain_hidden=r'<(?:ul|li)\b')
    relations = re.findall(r"""\brel\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", page, re.I)
    if ("</html>" not in page
            or re.search(r"[?&]page=\d|pager__item", page, re.I)
            or any("next" in html.unescape(rel.strip("'\"")).casefold().split() for rel in relations)):
        raise ValueError("Incomplete or paged ACMA list")
    stamp, = re.findall(r'"dateModified"\s*:\s*"([^"]+)"', page)
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?[+-](?:[01]\d|2[0-3]):[0-5]\d", stamp):
        raise ValueError("Invalid ACMA modification timestamp")
    modified = datetime.fromisoformat(stamp)
    label, = re.findall(r"Last updated:\s*(\d{1,2} [A-Za-z]+ \d{4})", page)
    if (modified.tzinfo is None or modified.date() != datetime.strptime(label, "%d %B %Y").date()
            or modified > now):
        raise ValueError("Inconsistent, or future ACMA dates")
    body, = re.findall(r"<h2>Undertakings the ACMA has accepted</h2>(.*?)</div>", page, re.S)
    parts = re.split(r"<h3[^>]*>(.*?)</h3>", body, flags=re.S)
    if parts[0].strip() or set(parts[1::2]) != ACTS or len(parts[1::2]) != len(ACTS):
        raise ValueError("Changed or missing Act sections")
    rows, skipped, empty = [], [], []
    for act, section in zip(parts[1::2], parts[2::2]):
        block = re.fullmatch(r"\s*(<ul\b[^>]*>)(.*?)</ul>\s*", section, re.S)
        if not block:
            raise ValueError(f"Changed list for {act}")
        items = re.findall(r"(<li\b[^>]*>)(.*?)</li>", block[2], re.S)
        if not block[2].strip() and not suppressed(block[1]):
            empty.append(act)
            continue
        if (not items or len(items) != section.count("<li")
                or re.sub(r"<li\b[^>]*>.*?</li>", "", block[2], flags=re.S).strip()):
            raise ValueError(f"Incomplete list for {act}")
        for index, (opening, item) in enumerate(items, 1):
            try:
                if "\ufffd" in html.unescape(opening + item):
                    skipped.append(f"{act} #{index} unreadable entry: {clean(item)[:100]}")
                    continue
                if suppressed(block[1] + opening + item):
                    skipped.append(f"{act} #{index} hidden or struck out: {clean(item)[:100]}")
                    continue
                rows.append(entry(act, item, modified))
            except ValueError:
                skipped.append(f"{act} #{index} {clean(item)[:100]}")
    if not rows:
        raise ValueError("No readable ACMA entries")
    return stamp, rows, skipped, empty


def run(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("name", nargs="?", help="Part of the listed name, case insensitive")
    parser.add_argument("--act", help="Part of the Act heading, alone or with a name")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term, act = plain(args.name), plain(args.act)
        if args.name is None and args.act is None:
            raise Invalid("Enter a business name or --act")
        for value in (args.name, args.act):
            if value is not None and not any(c.isalnum() for c in plain(value)):
                raise Invalid("Supply text for each filter")
        now = now or datetime.now(timezone.utc)
        body, _, final = nzfetch.fetch_bytes(URL, expect_json=False,
                                            allowed_hosts={"www.acma.gov.au"}, timeout=12, max_bytes=1000000)
        if final not in (URL, URL + "/"):
            raise ValueError("Unexpected destination for the requested page")
        page = body.decode("utf-8", "replace")
        stamp, rows, skipped, empty = parse(page, now)
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        if now - datetime.fromisoformat(stamp) > timedelta(days=366):
            meta["warning"] = "ACMA page over 366 days old. Current status unknown."
        matches = [r for r in rows if act in plain(r["act"]) and (not term or name_matches(term, r["name"]))]
        meta.update(source_entries=len(rows) + len(skipped), total=len(matches), paging_finished=True,
                    partial=bool(skipped or empty), skipped_count=len(skipped), skipped=skipped)
        if empty:
            note = "Coverage unknown for empty lists under " + ", ".join(empty) + "."
            meta["warning"] = (meta.get("warning", "") + " " + note).strip()
        if not matches:
            if meta["partial"]:
                return error_envelope(6, "No readable match on a partial ACMA list", meta)
            raise Invalid("No matching entry on this ACMA list")
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) or exc.status == 405 else 5
        return error_envelope(code, f"ACMA request failed. {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify ACMA list. {exc}", meta)


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(URL, LICENCE)
        print("Updated", meta.get("latest_data", "unknown"), "| retrieved", meta["retrieved_at"])
        if meta.get("warning"):
            print(meta["warning"])
        if meta.get("partial"):
            print("Partial list, skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print(meta["total"], "matches | single page")
            for row in data["results"]:
                print(row["name"], row["act"], row["listed_month"], row["note"] or "",
                      row["publication_url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
