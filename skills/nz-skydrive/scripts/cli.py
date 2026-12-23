#!/usr/bin/env python3
"""Read one SkyDrive New Zealand shuttle FAQ section."""
import argparse
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.skydrive.co.nz/help/"
OWNER = "SkyDrive (Ritchies)"
LICENCE = "Copyright SkyDrive. No open licence identified."
TOPICS = {
    "popular": "Most popular questions",
    "tickets": "Booking and tickets",
    "changes": "Changes and refunds",
    "stops": "Stops and schedules",
    "luggage": "Luggage",
    "lost": "Lost property",
    "fares": "Fares and discounts",
    "travel": "Travelling with us",
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


class Questions(HTMLParser):
    """Match each question to its labelled answer panel, stopping before the forms."""
    def __init__(self):
        super().__init__()
        self.sections = {}
        self.section = None
        self.heading = None
        self.parts = []
        self.pending = None
        self.target = None
        self.depth = 0
        self.modified = None
        self.finished = False

    def handle_starttag(self, tag, attrs):
        if self.finished:
            return
        attrs = dict(attrs)
        if tag == "meta" and attrs.get("property") == "article:modified_time":
            if self.modified:
                raise ValueError("Duplicate page date")
            self.modified = attrs.get("content")
        if self.depth:
            if tag in ("script", "style", "form", "iframe"):
                raise ValueError("Unexpected embedded content")
            if tag == "div":
                self.depth += 1
            if tag in ("p", "br", "li", "div", "h4", "h5"):
                self.parts.append("\n")
            return
        if tag == "h2" or (tag == "h3" and attrs.get("class") == "toggle-title" and self.section):
            if self.heading or self.pending:
                raise ValueError("Incomplete question")
            self.heading = tag
            self.parts = []
        if tag == "a" and self.heading == "h3":
            self.target = attrs.get("aria-controls")
        if tag == "div" and self.section and attrs.get("role") == "region":
            if not self.pending or not self.target or attrs.get("id") != self.target:
                raise ValueError("Unmatched answer panel")
            self.depth = 1
            self.parts = []

    def handle_data(self, data):
        if self.depth or self.heading:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if self.finished:
            return
        if self.depth:
            if tag == "div":
                self.depth -= 1
                if not self.depth:
                    lines = [" ".join(line.split()) for line in "".join(self.parts).splitlines()]
                    answer = "\n".join(filter(None, lines))
                    answer = answer.replace("[email protected]", "[contact omitted]")
                    if not answer:
                        raise ValueError("Empty answer")
                    self.sections[self.section].append({"question": self.pending, "answer": answer})
                    self.pending = self.target = None
            return
        if tag != self.heading:
            return
        title = " ".join("".join(self.parts).split())
        self.heading = None
        if tag == "h3":
            if not title or not self.target:
                raise ValueError("Missing question or answer reference")
            self.pending = title
        elif title == "Enquiries & feedback" and self.section:
            self.finished = True
        elif self.section or title == TOPICS["popular"]:
            if title not in TOPICS.values() or title in self.sections:
                raise ValueError("Changed FAQ heading")
            self.section = title
            self.sections[title] = []


def parse(page, topic):
    faq = Questions()
    faq.feed(page)
    faq.close()
    if (not faq.finished or page.count("</html>") != 1 or set(faq.sections) != set(TOPICS.values())
            or not all(faq.sections.values()) or not faq.modified):
        raise ValueError("Incomplete SkyDrive FAQ or missing modification date")
    modified = datetime.fromisoformat(faq.modified.replace("Z", "+00:00"))
    if modified.tzinfo is None or modified > datetime.now(timezone.utc):
        raise ValueError("Missing time zone or future modification time")
    # Every topic between the FAQ heading and the contact forms must be accounted for.
    block = page.partition(TOPICS["popular"])[2].partition("Enquiries &amp; feedback")[0]
    if block.count('class="inner-toggle-wrap"') != sum(map(len, faq.sections.values())):
        raise ValueError("Incomplete FAQ panels")
    rows = faq.sections[TOPICS[topic]]
    return rows, faq.modified


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("topic", choices=TOPICS)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, timeout=10, allowed_hosts={"www.skydrive.co.nz"})
        rows, date = parse(page, args.topic)
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except ValueError as exc:
        code, message, retry = 6, f"FAQ format error: {exc}", None
    else:
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=date)
        meta.update(section=TOPICS[args.topic], timezone="Pacific/Auckland",
                    total=len(rows), paging_complete=True,
                    scope="Published answers in this section only. Current operations unverified.")
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"{meta['section']} | {len(rows)} answers | Pacific/Auckland | {meta['scope']}")
            for row in rows:
                print(f"\n{row['question']}\n{row['answer']}")
            print(f"\n{URL} | Page modified {date} | Retrieved {meta['retrieved_at']}")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE), retry_after=retry)))
    else:
        print(f"{URL} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
