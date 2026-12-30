#!/usr/bin/env python3
"""Read Air Chathams baggage allowances and fees."""
import argparse
import html
import unicodedata
import re
import json
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


URL = "https://www.airchathams.co.nz/book-and-manage/baggage"
OWNER = "Air Chathams"
LICENCE = "Copyright Air Chathams. No open licence identified."
TOPICS = {"allowances": ("overview", "infant", "hand"), "fees": ("overview", "extra", "bulky")}
# Title fragments and expected markers in each non-empty paragraph.
PANELS = {
    "overview": ("fare and baggage allowances", ("Thrifty", "Thrifty", "Saver", "Full Economy",
                                                "per kilogram", "our network", "payload")),
    "extra": ("extra baggage", ("charge", "mainland", "Chatham Island", "payload")),
    "infant": ("an infant", ("months", "two additional items")),
    "hand": ("hand baggage", ("centimetres",)),
    "excluded": ("prohibited items", ()),
    "bulky": ("bulky or over-sized", ("bicycles", "per kilogram", "additional", "handling fee", "payload")),
}
SCOPE = ("Undated text only. Image and prohibited items excluded. Current charges and carriage unknown. "
         "Route prices can conflict with the general and duplicate Thrifty wording. Infant age and "
         "carry-on weight boundaries vary between sections. Dollar currency unspecified on this page.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def display(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def parse(page, topic):
    skipped = []
    parts = page.split('<div class="accordion-title">')[1:]
    if (len(parts) != len(PANELS) or page.count('class="accordion-body"') != len(parts)
            or page.count("</html>") != 1 or re.search(
                r'\brel\s*=\s*(?:["\x27](?:[^"\x27]*\s)?)?next\b|pagination|class=["\x27][^"\x27]*page-numbers', page, re.I)):
        raise ValueError("Incomplete or paged baggage FAQ")
    rows = {}
    for (key, (marker, checks)), block in zip(PANELS.items(), parts):
        panel = re.match(r'\s*<p>(.*?)</p>\s*</div>\s*<div class="accordion-body">\s*'
                         r'<div class="bedrooms-wrapper">((?:(?!</?div).)*)</div>\s*</div>\s*</div>',
                         block, re.S)
        if not panel or plain(marker) not in plain(display(panel[1])):
            raise ValueError(f"Changed {key} panel")
        if not checks or key not in TOPICS[topic]:
            continue
        content = panel[2]
        pattern = r"<p\b[^>]*>(.*?)</p>"
        paragraphs = list(filter(None, map(display, re.findall(pattern, content, re.S))))
        if (len(paragraphs) != len(checks) or display(re.sub(pattern, "", content, flags=re.S))
                or re.search(r"<(?:script|style|li|table|iframe)\b", content, re.I)
                or "\ufffd" in html.unescape(panel[0])
                or any(plain(word) not in plain(line) for word, line in zip(checks, paragraphs))):
            skipped.append(dict(section=key, heading=display(panel[1]), reason="Missing or changed baggage terms"))
            continue
        rows[key] = {"section": key, "heading": display(panel[1]), "paragraphs": paragraphs}
    if not rows:
        raise ValueError("No verifiable baggage sections")
    return [rows[key] for key in TOPICS[topic] if key in rows], skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("topic", choices=TOPICS)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        raw, _, final = nzfetch.fetch_bytes(URL, timeout=20, allowed_hosts={"www.airchathams.co.nz"},
                                            expect_json=False)
        if final != URL:
            raise ValueError("Unexpected baggage page redirect")
        rows, skipped = parse(raw.decode("utf-8", "replace"), args.topic)
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except ValueError as exc:
        code, message, retry = 6, f"FAQ format error: {exc}", None
    else:
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data="unknown")
        meta.update(topic=args.topic, total=len(rows), paging_complete=True, partial=True, scope=SCOPE,
                    skipped_count=len(skipped), skipped=skipped)
        if skipped:
            meta["scope"] += " Missing sections may change the terms. Check the original page."
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"{len(rows)} sections | {meta['scope']}")
            if skipped:
                print("Skipped", len(skipped), *skipped)
            for row in rows:
                print("", row["heading"], *row["paragraphs"], sep="\n")
            print(f"\n{URL} | Retrieved {meta['retrieved_at']}")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE), retry_after=retry)))
    else:
        print(f"{URL} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
