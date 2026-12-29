#!/usr/bin/env python3
"""Find personal search citations on the SBS Podcasts page."""
import html, re, unicodedata
import argparse
from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

HOST = "www.sbs.com.au"
BASE = "https://" + HOST
URL = BASE + "/audio/podcasts"
OWNER = "Special Broadcasting Service Corporation"
CREDIT = "© SBS. Personal, non-commercial search and citation only."
NOTE = ("Featured podcast links only. Page date and full catalogue coverage unknown. "
        "A series may appear under several headings. No confirmation of current episodes.")
SHELVES = ("PodcastSeriesShelf", "PodcastSeriesPlaylistShelf")
WITHDRAWN = re.compile(
    r"<(?:s|strike|del|script|style|template)\b|<[^>]*\s(?:hidden\b|aria-hidden=[\"']true)"
    r"|<[^>]*(?:display\s*:\s*none|visibility\s*:\s*hidden|line-through)", re.I)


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


def clean(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or unreadable text")
    return " ".join(value.split())


def attribute(tag, name):
    value, = re.findall(r'\s' + name + r'="([^"]*)"', tag)
    return html.unescape(value)


def citation(tag, body, heading):
    event = json.loads(attribute(tag, "data-clickevent"))
    if event["elementType"] == "PromoBlock":
        return None
    if event["elementType"] not in SHELVES or event.get("clickURL") != attribute(tag, "href"):
        raise ValueError("Unrecognised podcast link")
    path = event["clickURL"].removeprefix(BASE)
    if not re.fullmatch(r"/(?:[a-z0-9-]+/)+(?:podcast|podcastcollection)/[a-z0-9-]+", path):
        raise ValueError("Unexpected podcast destination")
    visible = html.unescape(re.sub(r"<[^>]*>", "", body)).strip()
    if event["elementType"] == "PodcastSeriesPlaylistShelf" and (
            (not visible and "<img" in body) or (visible == "More" and event.get("elementText") == "More")):
        # Playlists have separate thumbnail and More links to the same series.
        return None
    label = clean(visible)
    if clean(event["elementText"]) != label or WITHDRAWN.search(body) or WITHDRAWN.search(
            re.sub(r'data-clickevent="[^"]*"', '', tag)):
        raise ValueError("Unconfirmed title")
    if not heading or clean(event["sectionName"]) != heading:
        raise ValueError("Unconfirmed section heading")
    position = event["tileNumber"]
    if type(position) is not int or position < 1:
        raise ValueError("Unknown placement")
    return dict(section=heading, position=position, title=label, url=BASE + path,
                kind="collection" if "/podcastcollection/" in path else "series")


class VisibleLinks(HTMLParser):
    """Record offsets of headings and anchors outside withdrawn containers."""

    VOID = set("area base br col embed hr img input link meta param source track wbr".split())
    LABELS = {"series-audio-language": "audio_language", "series-itunes-category": "category"}

    def __init__(self, main):
        super().__init__()
        self.visible = set()
        self.playlists = {}
        self.cards = []
        self.main = main
        self.stack = []
        self.lines = [0] + [m.end() for m in re.finditer("\n", main)]
        self.feed(main)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        hidden = bool(self.stack and self.stack[-1][1]) or tag in ("del", "s", "strike", "template")
        for key, value in attrs:
            if key == "hidden" or (key == "aria-hidden" and (value or "").strip().lower() == "true"):
                hidden = True
            if key == "style" and re.search(
                r"display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)|line-through", value or "", re.I
            ):
                hidden = True
        # Scope the printed labels to this playlist card. Ordinary tiles have
        # neither label, even when their URLs contain language names.
        card = self.stack[-1][2] if self.stack else None
        marker = dict(attrs).get("data-testid") or ""
        if tag == "section":
            card = None
            if marker.startswith("AudioPlaylistShelf-"):
                card = {"labels": {}, "items": []}
                self.cards.append(card)
        self.stack.append((tag, hidden, card))
        if hidden:
            return
        line, column = self.getpos()
        offset = self.lines[line - 1] + column
        if card is not None:
            if tag == "span" and marker in self.LABELS:
                value = re.compile(r"<span\b[^>]*>([^<]+)</span>").match(self.main, offset)
                key = self.LABELS[marker]
                label = html.unescape(value[1]).strip() if value else ""
                labels = card["labels"]
                labels[key] = label if key not in labels and label and "\ufffd" not in label else None
            elif tag == "a":
                self.playlists[offset] = card
        if tag in ("h2", "a", "ul", "div"):
            self.visible.add(offset)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


def listings(page, empty=None, label_issues=None):
    page = visible_html(page, retain_hidden=r'<(?:a|h2)\b|\bdata-testid="stacked-tile"')
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "<!--" in page or "-->" in page:
        raise ValueError("Incomplete HTML comment")
    if "</html>" not in page or "<title>SBS Podcasts</title>" not in page:
        raise ValueError("Unrecognised or incomplete SBS page")
    main, = re.findall(r'<main id="main-content">(.*?)</main>', page, re.S)
    main = re.sub(r"<(script|style)\b.*?</\1>", "", main, flags=re.S | re.I)
    outside_links = re.sub(r"<a\b.*?</a>", "", main, flags=re.S)
    if re.search(r"unavailable|unable to load|failed to load|under maintenance|something went wrong",
                 outside_links, re.I):
        raise ValueError("Unverified podcast shelf")
    links = VisibleLinks(main)
    visible = links.visible
    # Series shelves use a tile list, while playlist shelves use a carousel.
    panels = list(re.finditer(r'<ul class="PodcastSeriesShelf-module__[^"]+__stackedTileList">\s*</ul>'
                              r'|<div [^>]*data-testid="playlist-carousel"[^>]*>\s*</div>', main))
    blank = []
    if panels:
        labels = list(re.finditer(r"<h2\b[^>]*>(.*?)</h2>", main, re.S))
        for panel in panels:
            label = next((h for h in reversed(labels) if h.end() <= panel.start()), None)
            if not label or label.start() not in visible or panel.start() not in visible:
                raise ValueError("Missing or hidden shelf heading")
            title = re.sub(r"<svg\b.*?</svg>", "", label[1], flags=re.S)
            blank.append(clean(html.unescape(re.sub(r"<[^>]*>", "", title)).replace("\u2060", "")))
    anchors = list(re.finditer(r'(<a\b[^>]*>)(.*?)</a>', main, re.S))
    if (len(anchors) != main.count("</a>") or len(anchors) != len(re.findall(r"<a\b", main))
            or re.search(r"""<(?:a|link)\b[^>]*\srel\s*=\s*(?:['"](?:[^'"]*\s)?)?next\b""", page, re.I)
            or re.search(r"""\bclass=['"][^'"]*pagination|Load more""", main, re.I)):
        raise ValueError("Incomplete or paged podcast links")
    candidates, skipped = [], []
    headings = re.finditer(r"<h2\b[^>]*>.*?</h2>", main, re.S)
    pending = next(headings, None)
    heading = None
    for pos, anchor in enumerate(anchors, 1):
        while pending and pending.end() <= anchor.start():
            # The decorative arrow inside the heading is hidden from screen readers.
            markup = re.sub(r"<svg\b.*?</svg>", "", pending[0], flags=re.S)
            text = html.unescape(re.sub(r"<[^>]*>", "", markup)).replace("\u2060", "")
            heading = None
            if pending.start() in visible and not WITHDRAWN.search(markup):
                heading = " ".join(text.split())
            pending = next(headings, None)
        tag, body = anchor.groups()
        if not (re.search(r"/(?:podcast|podcastcollection)/", tag)
                or 'data-testid="series-name"' in body
                or ("PodcastSeriesShelf" in tag and "tileNumber" in tag)):
            continue
        try:
            item = citation(tag, body, heading)
            if item and anchor.start() not in visible:
                raise ValueError("Withdrawn podcast entry")
            if item:
                item.update(audio_language=None, category=None)
                card = links.playlists.get(anchor.start())
                if card is not None:
                    card["items"].append(item)
                candidates.append(item)
        except (KeyError, ValueError, TypeError, RecursionError):
            label = " ".join(html.unescape(re.sub(r"<[^>]*>", "", body)).split())
            skipped.append(f"Main link {pos} {label[:120]} (unverified podcast entry)")
    for card in links.cards:
        labels, items = card["labels"], card["items"]
        if len(items) == 1:
            items[0].update(labels)
        if label_issues is not None and labels and (len(items) > 1 or None in labels.values()):
            label_issues.extend(f"{i['section']} position {i['position']}" for i in items)
    counts = Counter((r["section"], r["position"]) for r in candidates)
    rows = []
    for item in candidates:
        key = item["section"], item["position"]
        if counts[key] > 1:
            skipped.append(f"{key[0]} position {key[1]} {item['title']} (duplicate)")
        else:
            rows.append(item)
    if not rows:
        raise ValueError("No verifiable podcast links")
    if empty is not None:
        empty.extend(blank)
    return rows, skipped


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=20, max_bytes=8_000_000)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected source redirect")
    return body.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("phrase", help="Text from a title, section, SBS link path, audio language or category")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=CREDIT)
    try:
        phrase = parser.parse_args(argv).phrase
        if not plain(phrase):
            raise Invalid("Supply a non-blank search phrase")
        query = plain(clean(phrase))
        page = fetch_text(URL)
        meta = provenance(URL, OWNER, licence=CREDIT)
        empty, label_issues = [], []
        rows, skipped = listings(page, empty, label_issues)
        selected = []
        for row in rows:
            fields = {k: plain(row[k]) for k in ("title", "section", "audio_language", "category")}
            fields["path"] = plain(row["url"].removeprefix(BASE))
            matched = [k for k, value in fields.items() if query in value or query in value.replace(" & ", " and ")]
            if matched:
                selected.append(dict(row, matched_fields=matched))
        meta.update(total=len(rows) + len(skipped), returned=len(selected), skipped_count=len(skipped),
                    skipped=skipped, partial=True, paging_complete=True, page_date=None, note=NOTE)
        if empty:
            meta["note"] += f" Could not verify featured links for {', '.join(empty)}. Other podcasts unknown."
        if label_issues:
            meta["note"] += f" Unverified playlist labels at {', '.join(label_issues)}."
        if not selected:
            if skipped or empty or label_issues:
                return error_envelope(6, "No verified match on incomplete page", meta)
            return error_envelope(2, "No match in featured podcast links", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify SBS podcast page ({exc})", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], URL, *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(CREDIT, m["note"])
        print(m["returned"], "of", m["total"], "featured entries. Partial coverage.",
              m["skipped_count"], "skipped.", *m["skipped"])
        for r in doc["results"]:
            print(r["section"], r["title"], r["kind"], r["url"],
                  *filter(None, (r["audio_language"], r["category"])),
                  "Matched " + ", ".join(r["matched_fields"]), sep=" | ")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
