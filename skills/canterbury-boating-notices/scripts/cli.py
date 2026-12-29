#!/usr/bin/env python3
"""Read Canterbury Harbourmaster boating notices and navigation hazard listings."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urljoin, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

ROOT = "https://www.ecan.govt.nz/"
URLS = {"events": "https://www.ecan.govt.nz/do-it-online/harbourmasters-office/recreational-boating/events-notices",
        "hazards": "https://www.ecan.govt.nz/do-it-online/harbourmasters-office/hazards-boating-notices-and-events"}
HEADINGS = {"events": "Boating events, reservations and notices", "hazards": "Hazards and navigation safety events"}
SECTIONS = {"events": ["Upcoming events", "Temporary boating notices", "Harbourmaster's approvals and directions"],
            "hazards": ["Current navigation safety alerts"]}
OWNER = "Environment Canterbury"
RIGHTS = "© Environment Canterbury. Personal, informational and non-commercial use only."
NOTE = ("Current status and safety unknown. Non-exhaustive. Old entries can remain. Page edits may predate listings. "
        "Dates and times as printed (NZ context, Pacific/Auckland). Missing dates and years unknown. "
        "Documents and images linked only. Event and temporary notice links may differ.")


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
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def fold(value):
    return plain(value)


def target(href):
    url = urljoin(ROOT, html.unescape(href))
    if not url.startswith((ROOT + "assets/", ROOT + "document/download?uri=")):
        raise ValueError("Unexpected notice link")
    return url


def document(heading, item):
    if "�" in item:
        raise ValueError("Unreadable document")
    # The last approval includes an empty anchor to a different temporary notice.
    anchors = re.findall(r'<a\b[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', item, re.S)
    if len(anchors) != item.count("<a ") or len(anchors) != item.count("</a>"):
        raise ValueError("Incomplete document link")
    (link, title), = [(target(href), clean(label)) for href, label in anchors if clean(label)]
    if title != clean(item):
        raise ValueError("Unexpected text outside a document label")
    return dict(section=heading, title=title, date_label=None, text=None, links=[link])


def documents(heading, body, skipped):
    listing, = re.findall(r"<ul>(.*?)</ul>", body, re.S)
    items = re.findall(r"<li>(.*?)</li>", listing, re.S)
    if (not items
            or len(items) != body.count("<li") or len(items) != body.count("</li>")
            or re.sub(r"<li>.*?</li>", "", listing, flags=re.S).strip()):
        raise ValueError("Incomplete document list")
    result = []
    for number, item in enumerate(items, 1):
        try:
            result.append(document(heading, item))
        except ValueError:
            skipped.append(clean(item) or f"{heading} #{number}")
    return result


def notice(heading, card):
    if "�" in card:
        raise ValueError("Unreadable notice")
    match = re.fullmatch(r'(.*?)</h3>\s*(?:<(p|div) class="listpage-item__subtitle">(.*?)</\2>)?(.*)', card, re.S)
    if not match:
        raise ValueError("Missing notice title or date")
    title, _, date_label, text = match.groups("")
    if "listpage-item__subtitle" in text:
        raise ValueError("Malformed date subtitle")
    links = [target(href) for href in re.findall(r'<a\b[^>]*?href="([^"]+)"', text)]
    if (len(links) != text.count("<a ") or len(links) != text.count("</a>")
            or len(re.findall(r"<p\b", text)) != text.count("</p>")
            or not clean(title)):
        raise ValueError("Incomplete notice text or links")
    # Wrapped thumbnails are already represented by their full-size link.
    unwrapped = re.sub(r"<a\b[^>]*>.*?</a>", "", text, flags=re.S)
    images = re.findall(r'<img\b[^>]*?\ssrc="([^"]+)"', unwrapped)
    if len(images) != unwrapped.count("<img"):
        raise ValueError("Incomplete inline image")
    links = list(dict.fromkeys(links + [target(src) for src in images]))
    record = dict(section=heading, title=clean(title), date_label=clean(date_label) or None,
                  text=clean(text), links=links)
    if "7qam" in record["text"]:
        record["uncertainty"] = "Source prints 7qam. Start time unknown."
    return record


def notices(heading, body, topic, skipped):
    prefix, *cards = body.split("<h3>")
    if (not cards or clean(prefix) or len(cards) != body.count("<h3") or len(cards) != body.count("</h3>")
            or not 0 < body.count('class="listpage-item__subtitle"') <= len(cards)
            or (topic == "events" and len(cards) != body.count('class="row listpage-item"'))):
        raise ValueError("Changed notice layout")
    result = []
    for number, card in enumerate(cards, 1):
        try:
            result.append(notice(heading, card))
        except ValueError:
            skipped.append(clean(card.split("</h3>", 1)[0]) or f"{heading} #{number}")
    if not result and (topic == "hazards" or len(cards) > 1):
        raise ValueError("No verifiable notices")
    return result


def parse(page, topic):
    if (page.count("</html>") != 1 or f"<h1>{HEADINGS[topic]}</h1>" not in page
            or re.findall(r'<base href="([^"]+)"', page) != [ROOT]
            or re.search(r"""\brel\s*=\s*['"][^'"]*\bnext\b|\bclass\s*=\s*['"][^'"]*pagin"""
                         r"""|\bhref\s*=\s*['"][^'"]*(?:\?|&(?:amp;)?)(?:page|start|offset)=\d+""", page, re.I)):
        raise ValueError("Unexpected, truncated or paginated boating page")
    stamp, = re.findall(r'Last updated:</strong>\s*<time datetime="([^"]+)">', page)
    edited = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").date().isoformat()
    section, = re.findall(r'<section class="content-area">(.*?)</section>', page, re.S)
    parts = re.split(r'<h2\b[^>]*>(.*?)</h2>', section, flags=re.S)
    if ([clean(h) for h in parts[1::2]] != SECTIONS[topic] or "<h3" in parts[0]
            or section.count("<div") != section.count("</div>")):
        raise ValueError("Missing or changed boating section")
    skipped = []
    rows = notices(SECTIONS[topic][0], parts[2], topic, skipped)
    card_count = len(rows)
    for heading, body in zip(SECTIONS[topic][1:], parts[4::2], strict=True):
        rows.extend(documents(heading, body, skipped))
    if topic == "events" and len(rows) == card_count:
        raise ValueError("No verifiable documents")
    return edited, rows, skipped


def select(rows, term):
    for row in rows:
        if any(term in fold(row[f] or "") for f in ("title", "date_label", "text")):
            yield row
        elif row["text"] is None:
            # Some generic document labels omit the waterway found in the linked PDF name.
            filename = unquote(urlsplit(row["links"][0]).path).rsplit("/", 1)[-1]
            if filename.lower().endswith(".pdf") and (
                    term in fold(filename) or term in fold(filename.replace("_", " "))):
                yield dict(row, matched_filename=filename)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != requested.scheme or received.hostname != requested.hostname
            or received.port not in (None, 443) or received.query
            or unquote(received.path).rstrip("/") != requested.path.rstrip("/")):
        raise ValueError("Redirect changed the requested council page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("topic", choices=URLS)
    parser.add_argument("--find", help="substring of a title, date label, body or document PDF filename")
    parser.add_argument("--json", action="store_true")
    url = URLS["events"]
    try:
        args = parser.parse_args(argv)
        url = URLS[args.topic]
        term = fold(args.find.strip()) if args.find is not None else ""
        if args.find is not None and not term:
            raise InputError("Supply a nonblank search phrase")
        page = fetch_text(url, allowed_hosts={"www.ecan.govt.nz"}, timeout=15, max_bytes=1_000_000)
        edited, rows, skipped = parse(page, args.topic)
        selected = list(select(rows, term))
        if skipped and not selected:
            raise ValueError(f"Cannot verify a match. Skipped {len(skipped)}: {', '.join(skipped)}")
        if rows and not selected:
            raise InputError("No matching listing on this page. Conditions and safety unknown.")
        meta = provenance(url, OWNER, licence=RIGHTS, latest_data=edited)
        meta.update(total=len(rows) + len(skipped), matched=len(selected),
                    paging_complete=not skipped, scope=HEADINGS[args.topic],
                    note=NOTE, date_basis="Council page edit only")
        data = result_envelope(selected, meta)
        warnings = [f"{row['title']}: {label} unknown" for row in rows if row["text"] is not None
                    for field, label in (("date_label", "date"), ("text", "notice text")) if not row[field]]
        if skipped:
            meta.update(skipped_count=len(skipped), skipped=skipped)
            warnings.append(f"Skipped {len(skipped)} listings: {', '.join(skipped)}")
        if warnings:
            data["warnings"] = warnings
        return data
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify boating notices: {exc}", provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{RIGHTS}\n{meta['scope']} · {meta['matched']} of {meta['total']} listings on one page · {meta['note']}")
        for warning in data.get("warnings", []):
            print(warning)
        for row in data["results"]:
            print(f"{row['section']} · {row['title']}")
            if "matched_filename" in row:
                print("Matched PDF filename", row["matched_filename"])
            if row["text"] is not None:
                print(row["date_label"] or "Date unknown")
                if row["text"]:
                    print(row["text"])
            if row.get("uncertainty"):
                print(row["uncertainty"])
            for link in row["links"]:
                print(link)
        print(f"{meta['source_url']} · Page edit {meta['latest_data']} · retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
