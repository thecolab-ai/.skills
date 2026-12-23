#!/usr/bin/env python3
"""Read Auckland Transport fare caps or discount conditions for personal use."""
import argparse
from datetime import datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import provenance, result_envelope, error_envelope

HOST = "at.govt.nz"
BASE = "https://at.govt.nz/bus-train-ferry/"
OWNER = "Auckland Transport"
PAGES = {
    "cap": ("at-hop-card/7-day-fare-cap-for-auckland-public-transport", "7-day fare cap for Auckland public transport"),
    "discounts": ("fares-and-discounts/discounted-fares", "Discounted fares"),
}
TERMS = "© Auckland Transport. Personal, non-commercial use only."
UNSAFE = re.compile(r"<(?:s|strike|del|script|table|img|template|noscript)\b|\bhidden\b|display\s*:\s*none|line-through|\ufffd", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok):
    if not ok:
        raise ValueError("unverified fare rules")


def text(raw):
    # AT may split one word between neighbouring formatting spans.
    value = re.sub(r"<br\s*/?>", " ", raw, flags=re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).replace("\u200b", "").split())


def section_lines(markup):
    require(not UNSAFE.search(markup))
    parts = re.findall(r"<(p|li|h3)\b[^>]*>(.*?)</\1>", markup, re.S)
    values = [text(body) for _, body in parts]
    require(values and all(values))
    remainder = re.sub(r"<(p|li|h3)\b[^>]*>.*?</\1>", "", markup, flags=re.S)
    require(not text(remainder) and not re.search(r"</?(?:p|li|h\d)\b", remainder))
    return values


class BlockVisibility(HTMLParser):
    """Keep inactive blocks as boundaries so their text cannot move to another group."""

    def __init__(self):
        super().__init__()
        self.inactive = []
        self.stack = []

    def handle_starttag(self, tag, attrs):
        if tag in "area base br col embed hr img input link meta param source track wbr".split():
            return
        inactive = (self.stack and self.stack[-1][1]) or bool(UNSAFE.search(self.get_starttag_text()))
        self.stack.append((tag, inactive))
        if tag == "at-text-block":
            self.inactive.append(inactive)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


def parse(page, mode, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("</html>" in page and f"<title>{PAGES[mode][1]}</title>" in page
            and not re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=""", page, re.I))
    (stamp, printed), = re.findall(r'Last updated <time datetime="([^"]+)">([^<]+)</time>', page)
    modified = datetime.strptime(printed, "%d/%m/%Y").date()
    require(modified <= today and modified.isoformat() == stamp)
    links, = re.findall(r"<at-page-index\b[^>]*?links='([^']+)'", page)
    index = json.loads(html.unescape(links))
    require(isinstance(index, list) and index)
    blocks = re.findall(r"<at-text-block\b.*?</at-text-block>", page, re.S)
    require(blocks and len(blocks) == page.count("<at-text-block") == page.count("</at-text-block>"))
    visibility = BlockVisibility()
    visibility.feed(page)
    visibility.close()
    require(len(visibility.inactive) == len(blocks))
    blocks = [block.replace("<at-text-block", "<at-text-block hidden", 1) if inactive else block
              for block, inactive in zip(blocks, visibility.inactive)]
    if mode == "discounts" and text(blocks[-1]) == "Public transport payment terms of use." and "<h2" not in blocks[-1]:
        blocks.pop()
    body = "\n".join(blocks)
    heads = list(re.finditer(r'<h2\b[^>]*\sid="([^"]+)"[^>]*>(.*?)</h2>', body, re.S))
    require(heads and len(heads) == body.count("<h2") == body.count("</h2>"))
    sections = {}
    for i, head in enumerate(heads):
        stop = heads[i + 1].start() if i + 1 < len(heads) else len(body)
        next_block = body.rfind("<at-text-block", head.end(), stop)
        if next_block >= 0 and not text(body[next_block:stop]):
            stop = next_block
        key = "#" + head[1]
        require(key not in sections)
        parent = body[body.rindex("<at-text-block", 0, head.start()):head.start()].partition(">")[0]
        sections[key] = (text(head[2]), parent + head[0], body[head.end():stop])
    expected = [entry["targetId"] for entry in index]
    require(len(set(expected)) == len(index) and set(sections) <= set(expected))
    require(list(sections) == [key for key in expected if key in sections])
    rows, skipped, conditions = [], [], []
    if mode == "discounts":
        require(expected[0] in sections)
        conditions = section_lines(body[:body.rindex("<at-text-block", 0, heads[0].start())])
        require("registered AT HOP" in conditions[0] and "contactless" in conditions[0])
    for pos, entry in enumerate(index):
        heading, key = entry["title"], entry["targetId"]
        require(isinstance(heading, str) and heading.strip())
        if heading in {"Find your fare", "Check what concessions you may be eligible for", "Contact us"}:
            continue
        try:
            require(key in sections)
            # A missing next heading can leave its paragraphs under this one.
            if pos + 1 < len(index) and index[pos + 1]["title"] != "Contact us":
                require(expected[pos + 1] in sections)
            label, raw, content = sections[key]
            require(label == heading and not UNSAFE.search(raw))
            lines = section_lines(content)
            summary = " ".join(lines)
            if mode == "discounts":
                require("HOP card" in summary and re.search(r"\d+%|\bfree\b|subsidised", summary, re.I))
            elif "About the" in heading:
                require("contactless" in summary.lower() and "does not apply" in summary and "$" in summary)
            elif "does not apply" in heading:
                require("monthly pass" in summary and "ineligible" in summary and "Scenario 1" in lines)
            rows.append(dict(heading=heading, lines=lines))
        except ValueError:
            skipped.append(heading)
    require(rows)
    return rows, skipped, conditions, modified


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=PAGES)
    parser.add_argument("--group", help="Part of a discount group heading, discounts only")
    parser.add_argument("--json", action="store_true")
    url = BASE + PAGES["discounts"][0]
    try:
        args = parser.parse_args(argv)
        url = BASE + PAGES[args.mode][0]
        term = " ".join((args.group or "").casefold().split())
        if args.group is not None and (args.mode != "discounts" or not any(c.isalnum() for c in term)):
            raise Invalid("Supply a group name with discounts only")
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=900000)
        today = datetime.now(NZ).date()
        rows, skipped, conditions, modified = parse(page, args.mode, today)
        selected = [r for r in rows if term in r["heading"].casefold()]
        meta = provenance(url, OWNER, licence=TERMS, latest_data=modified.isoformat())
        warning = "Published wording only. Read exceptions and examples together. Eligibility and trip charges unknown."
        if (today - modified).days > 365:
            warning += " Page over a year old. Current rules unknown."
        if skipped:
            warning += " Incomplete rules. Verify missing conditions with AT before use."
        meta.update(currency="NZD", timezone="Pacific/Auckland", warning=warning, conditions=conditions,
                    listed=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    match="matched" if selected else ("unknown" if skipped else "no match"))
        return result_envelope(selected, meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        return error_envelope(code, str(exc) if code == 2 else "Cannot verify AT rules", provenance(url, OWNER))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(m["source_url"], doc["error"]["message"], file=sys.stderr)
    else:
        print(TERMS, m["source_url"], "Updated", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["listed"], m["match"], "(one page, NZD, Pacific/Auckland)")
        print(m["warning"], *m["conditions"], sep="\n")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"], sep=" | ")
        for row in doc["results"]:
            print(row["heading"], *row["lines"], sep="\n")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
