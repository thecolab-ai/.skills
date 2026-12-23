#!/usr/bin/env python3
"""Read the published Customs traveller limits and conditions together."""
import argparse
from datetime import datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

ROOT = "https://www.customs.govt.nz/travel-to-and-from-new-zealand/"
URLS = {"duty-free": ROOT + "duty-free-shopping",
        "cash": ROOT + "border-cash-report-and-stored-value-instruments-report"}
OWNER = "New Zealand Customs Service"
LICENCE = "Adapted from Crown copyright New Zealand Customs data under CC BY 4.0."
# Minimum number of published paragraphs, subheadings and list items per section.
DUTY = {"Duty-free items": 7, "Concessions / allowances": 13,
        "Alcohol limits": 10, "Tobacco limits": 10}
CASH = {"Who must complete a report": 7, 'What "cash" is': 9,
        'What "stored value instruments" (SVIs) are': 21}
SCOPE = {
    "duty-free": "Traveller concessions only. Excludes tobacco FAQs.",
    "cash": "Reporting scope and definitions only. Excludes procedure, deadlines and penalties.",
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


class Text(HTMLParser):
    """Keep list hierarchy, conjunctions and subheadings in source order."""
    def __init__(self):
        super().__init__()
        self.stack = []
        self.lines = []
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "hr"):
            self.lines.append((0, []))
            return
        if tag not in ("p", "ul", "li", "strong", "a", "h3"):
            raise ValueError("Unexpected content in rule")
        self.stack.append(tag)
        if tag == "ul":
            self.depth += 1
        if tag in ("p", "li", "h3"):
            self.lines.append((self.depth, []))

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            raise ValueError("Unbalanced rule content")
        if tag == "ul":
            self.depth -= 1

    def handle_data(self, data):
        if self.lines:
            self.lines[-1][1].append(data)
        elif data.strip():
            raise ValueError("Missing rule container")


def read_text(block, count):
    parser = Text()
    parser.feed(block)
    parser.close()
    lines = []
    for depth, parts in parser.lines:
        text = " ".join("".join(parts).split())
        if text:
            prefix = "  " * (depth - 1) + "- " if depth else ""
            lines.append(prefix + text)
    if parser.stack or len(lines) < count:
        raise ValueError("Incomplete paragraphs or list items")
    return "\n".join(lines)


def parse(page, topic):
    if page.count("</html>") != 1 or re.search(r'rel=["\x27]next', page, re.I):
        raise ValueError("Expected one unpaginated Customs page")
    stamp, = re.findall(r"Page updated: ([^<]+)</span>", page)
    date = datetime.strptime(stamp, "%I.%M%p %d %B %Y").date()
    if date > datetime.now(NZ).date():
        raise ValueError("Future page date")
    title, = re.findall(r"<h1[^>]*>\s*([^<>]+?)\s*</h1>", page)
    rows = []
    if topic == "duty-free":
        if title != "Duty-free shopping":
            raise ValueError("Wrong duty-free page")
        block, = re.findall(r'<div class="rte">(.*?)</div>', page, re.S)
        block, marker, _ = block.partition('<p>More detailed information on tobacco limits')
        pieces = re.split(r"<h2>(?:<a [^>]+></a>)?([^<]+)</h2>", block)
        if not marker or pieces[0].strip() or pieces[1::2] != list(DUTY):
            raise ValueError("Changed duty-free sections")
        for heading, body in zip(pieces[1::2], pieces[2::2]):
            rows.append({"heading": heading, "text": read_text(body, DUTY[heading])})
        required = ("NZ$", "years or older", "litres", "cigarettes", "grams", "personal use",
                    "do not apply", "Children", "Pre-owned", "declare it")
    else:
        if title != "Border Cash Report and Stored Value Instruments Report":
            raise ValueError("Wrong cash page")
        intro, = re.findall(r'<div class="hero__content__description">(.*?)</div>', page, re.S)
        rows.append({"heading": title, "text": read_text(intro, 2)})
        panels = re.findall(r'<details [^>]*>(.*?)</details>', page, re.S)
        for heading, count in CASH.items():
            matches = [p for p in panels if f'>{html.escape(heading)}</span>' in p]
            panel, = matches
            body, = re.findall(r'<div class="accordion__content">(.*?)</div>', panel, re.S)
            rows.append({"heading": heading, "text": read_text(body, count)})
        required = ("foreign currency equivalent", "unless an exemption", "physical currency",
                    "Stored value instruments do not include", "precious stones")
        amounts = [re.findall(r"NZ\$[\d,]+ or more", row["text"]) for row in rows[:2]]
        if not amounts[0] or amounts[0] != amounts[1]:
            raise ValueError("Missing or conflicting reporting thresholds")
    text = "\n".join(row["text"] for row in rows)
    if not all(word in text for word in required):
        raise ValueError("Missing limits or conditions")
    return rows, date.isoformat()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("topic", choices=URLS)
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        url = URLS[args.topic]
        page = nzfetch.fetch_text(url, timeout=12, allowed_hosts={"www.customs.govt.nz"})
        rows, date = parse(page, args.topic)
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except ValueError as exc:
        code, message, retry = 6, f"Customs page incomplete or changed: {exc}", None
    else:
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=date)
        meta.update(total=len(rows), paging_complete=True, scope=SCOPE[args.topic],
                    currency="NZD", freshness="Unknown. Page date only, legal effect unverified.")
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"{OWNER} | {len(rows)} sections | NZD | {meta['scope']}")
            print(f"Page updated {date} | Freshness: {meta['freshness']}")
            for row in rows:
                print(f"\n{row['heading']}\n{row['text']}")
            print(f"\n{url} | Retrieved {meta['retrieved_at']} | {LICENCE}")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER, licence=LICENCE), retry_after=retry)))
    else:
        print(f"{url} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
