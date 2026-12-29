#!/usr/bin/env python3
"""Read one letter of Canberra's official Recyclopaedia directory."""
import html, re, unicodedata
import argparse
from collections import Counter
from html.parser import HTMLParser
import json
from urllib.parse import parse_qs, urlsplit
from pathlib import Path
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

HOST = "www.cityservices.act.gov.au"
BASE = f"https://{HOST}/recyclopaedia/"
INDEX = BASE + "recyclopaedia-a-z-listing"
PREFIX = INDEX + "?result_1335306_result_page="
OWNER = "ACT Government City and Environment Directorate"
CREDIT = "© ACT Government. Unaltered personal or internal non-commercial use only."
NOTICE = ("One A–Z letter only. Directory summaries, update dates unknown. "
          "Check the linked full entries for conditions, safety information and exceptions.")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


PAGING = re.compile(
    r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?next(?:\s|["'])|next(?=[\s>]))"""
    r"""|<a\b[^>]*\bhref\s*=\s*["']?[^"'<>\s]*(?:\?|&(?:amp;)?)page=\d+"""
    r"""|>\s*Load more""", re.I,
)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=900000,
                                        expect_json=False)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or query")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def visible(value):
    decoded = html.unescape(value)
    if "\ufffd" in decoded:
        raise ValueError("unreadable text or entity")
    return " ".join(decoded.split())


def entry(raw, letter):
    match = re.fullmatch(r'<a href="([^"]+)" title="([^"]*)">\s*'
                         r'<div class="col-md-6">\s*<div class="spf-article-card equal-height">\s*'
                         r'<span class="spf-article-card--title">\s*<h2>([^<>]+)</h2>\s*</span>\s*'
                         r'<div class="spf-article-card--body">\s*<p>((?:[^<>]|</?(?:p|br|strong|em|b)\s*/?>)+)</p>\s*'
                         r'<p><strong>Read more\.\.\.</strong></p>\s*</div>\s*</div>\s*</div>\s*</a>', raw)
    if not match:
        raise ValueError("unrecognised or incomplete summary")
    link, title, name, summary = map(visible, match.groups())
    summary = visible(re.sub("<[^>]+>", " ", match[4]))
    path = re.fullmatch(re.escape(BASE + "items/") + r"([a-z])/([A-Za-z0-9][A-Za-z0-9,_.%-]*)", link)
    if not name or name != title or not summary or not name.upper().startswith(letter) or not path:
        raise ValueError("unverified title, summary or item link")
    if path[1] != letter.lower():
        # A combined title can point to the second subject's entry.
        subject = plain(path[2])
        if not subject.startswith(path[1]) or not plain(name).endswith(" and " + subject):
            raise ValueError("unverified cross-reference")
    return dict(item=name, summary=summary, url=link)


class Visibility(HTMLParser):
    """Track explicit hiding on wrappers outside the card markup."""
    def __init__(self):
        super().__init__()
        self.stack = []
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        values = {k: (v or "").casefold().strip() for k, v in attrs}
        hidden = bool((self.stack and self.stack[-1][1]) or tag in ("template", "noscript", "del", "s", "strike")
                      or "hidden" in values or values.get("aria-hidden") == "true"
                      or {"hidden", "d-none", "sr-only", "visually-hidden"} & set(values.get("class", "").split())
                      or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden|line-through", values.get("style", "")))
        if tag == "a":
            self.hidden.append(hidden)
        if tag not in "area base br col embed hr img input link meta param source track wbr".split():
            self.stack.append((tag, hidden))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


def parse(page, letter):
    page = visible_html(page, retain_hidden=r'<(?:a|span|div|section)\b')
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ("</html>" not in page or "<!--" in page or
            PAGING.search(page) or re.search("pagination", page, re.I)):
        raise ValueError("Incomplete or paged A–Z index")
    before, section = page.split("<h1>A-Z listing</h1>")
    cards, nav = section.split('<div class="az-list">')
    if f'href="{PREFIX}{letter}">{letter}</a>' not in nav.split("</div>")[0]:
        raise ValueError("Letter not confirmed by the A–Z links")
    visibility = Visibility()
    visibility.feed(before)
    visibility.hidden.clear()
    visibility.feed(cards)
    anchor = re.compile(r"<a\b[^>]*>.*?</a>", re.S)
    anchors = anchor.findall(cards)
    if (not anchors or len(anchors) != len(re.findall(r"<a\b", cards, re.I))
            or len(anchors) != cards.count("</a>") or len(anchors) != len(visibility.hidden)
            or "spf-article-card" in anchor.sub("", cards)):
        raise ValueError("Cannot verify all entries on this letter page")
    parsed, issues = [], []
    for pos, raw in enumerate(anchors, 1):
        try:
            if visibility.hidden[pos - 1]:
                raise ValueError("hidden entry")
            parsed.append((pos, entry(raw, letter)))
        except ValueError as exc:
            heading = re.search(r"<h2>([^<>]+)</h2>", raw)
            label = ""
            if heading and not visibility.hidden[pos - 1]:
                # The anchor can be visible while the title wrapper is hidden.
                title = Visibility()
                title.feed(raw[:heading.start(1)])
                if title.stack and title.stack[-1] == ("h2", False):
                    label = " " + " ".join(html.unescape(heading[1]).split())
            issues.append(f"{letter} item {pos}{label}: {exc}")
    links = Counter(r["url"] for _, r in parsed)
    titles = Counter(r["item"].casefold() for _, r in parsed)
    rows = []
    for pos, row in parsed:
        if links[row["url"]] != 1 or titles[row["item"].casefold()] != 1:
            issues.append(f"{letter} item {pos} {row['item']}: duplicate link or name")
        else:
            rows.append(row)
    if not rows:
        raise ValueError("No verifiable summaries for this initial")
    return rows, issues


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--letter", type=str.upper, required=True, help="one A–Z index letter")
    parser.add_argument("--item", help="name fragment within that letter, with a final-s fallback")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if not re.fullmatch("[A-Z]", args.letter):
            raise ValueError("Use one letter from A to Z")
        term = plain(args.item or "")
        if args.item is not None and not term:
            raise ValueError("Nonblank item text required")
    except ValueError as exc:
        return error_envelope(2, str(exc), provenance(INDEX, OWNER))
    url = PREFIX + args.letter
    try:
        page = fetch_text(url)
        rows, skipped = parse(page, args.letter)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              "Cannot access directory. Check available letters on " + INDEX,
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Recyclopaedia listing: {exc}", provenance(url, OWNER))
    results = [r for r in rows if term in plain(r["item"])]
    meta = provenance(url, OWNER, licence=CREDIT)
    meta.update(latest_data=None, letter=args.letter, scope=NOTICE, total=len(rows)+len(skipped),
                returned=len(results), partial=bool(skipped), skipped_count=len(skipped),
                skipped=skipped, paging_complete=True)
    # "Aerosols" is listed under "Aerosol cans". Prefer literal matches.
    if (not results and not skipped and re.fullmatch(r"[a-z]{4,}s", term)
            and not term.endswith(("ss", "is", "us"))):
        singular = term[:-1]
        results = [r for r in rows if re.search(rf"\b{singular}\b", plain(r["item"]))]
        if results:
            meta["returned"] = len(results)
            meta["scope"] += f" Matched the whole word '{singular}' after removing the final s."
    if not results and skipped:
        return error_envelope(6, "Cannot confirm a match with unreadable items", meta)
    elif not results:
        return error_envelope(2, f"No matching verified name under {args.letter}. Other letters not searched.", meta)
    return result_envelope(results, meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(CREDIT, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "under", m["letter"], m["scope"])
        for issue in m["skipped"]:
            print("Partial:", issue)
        for row in doc["results"]:
            print(row["item"], row["summary"], row["url"], sep="\n")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
