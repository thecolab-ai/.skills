#!/usr/bin/env python3
"""Read NSW recreational fishing fees and exemption wording."""
import argparse
from datetime import date, datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://www.nsw.gov.au/regional-and-primary-industries/fishing/recreational-fishing-fee"
PAGES = {"fees": URL, "exemptions": URL + "/exemptions"}
OWNER = "NSW Government"
CREDIT = "© State of New South Wales. For current information go to www.nsw.gov.au. CC BY 4.0, reformatted."
NOTICE = "Page revisions only. Effective dates unknown. Check exemptions and proof requirements together."
HEADINGS = {
    "fees": ("Who needs to pay the fee", "Pay your licence fee", "Check if you are exempt",
             "Request a refund", "Carry proof of payment", "Replace a lost or stolen receipt"),
    "exemptions": ("Who does not need to pay the fishing licence fee", "Cards that do not qualify",
                   "What to take when fishing", "Exemption certificates for businesses", "Tweed concession area"),
}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def lines(markup):
    # Keep nested lists in source order. A list item can itself contain a paragraph.
    chunks = re.split(r"</?(?:p|li|h3)\b[^>]*>", markup)
    parts = [" ".join(unescape(re.sub(r"<[^>]*>", "", s)).split()) for s in chunks]
    return [s for s in parts if s]


def parse(page, topic, today):
    if (not page.rstrip().endswith("</html>") or "\ufffd" in page
            or re.search(r"""rel=['"]next""", page, re.I)
            or re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [PAGES[topic]]):
        raise ValueError("unverified, paged or incomplete page")
    stamp, = re.findall(r'"dateModified":\s*"([^"]+)"', page)
    age = (today - date.fromisoformat(stamp)).days
    if age < 0:
        raise ValueError("future revision")
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    blocks = re.split(r"<h2>(.*?)</h2>", main, flags=re.S)
    blocks[-1] = blocks[-1].split("<nav", 1)[0]
    if blocks[1::2] != list(HEADINGS[topic]) and topic == "exemptions":
        raise ValueError("changed exemption sections")
    sections = {}
    for name, body in zip(blocks[1::2], blocks[2::2]):
        if name not in HEADINGS[topic]:
            continue
        if name in sections or "<table" in body:
            raise ValueError("unexpected section layout")
        for tag in ("li", "ul", "ol", "p"):
            if len(re.findall(fr"<{tag}\b", body)) != body.count(f"</{tag}>"):
                raise ValueError("unbalanced text in " + name)
        sections[name] = lines(body)
    if tuple(sections) != HEADINGS[topic] or not all(sections.values()):
        raise ValueError("missing rule text")
    result = dict(topic=topic, source_url=PAGES[topic], page_modified=stamp, sections=sections,
                  warning="Page over a year old. May be stale." if age > 365 else None)
    if topic == "fees":
        prices = {}
        for line in sections["Pay your licence fee"]:
            if "$" in line:
                match = re.fullmatch(r"\$(\d+(?:\.\d{2})?) for (.+)", line)
                if not match or match[2] in prices:
                    raise ValueError("unrecognised or duplicate price")
                prices[match[2]] = match[1]
        if (not {"three days", "one month", "one year", "three years"} <= prices.keys()
                or "one-month" not in " ".join(sections["Carry proof of payment"])):
            raise ValueError("incomplete schedule or receipt conditions")
        result["fees_aud"] = prices
    else:
        area = " ".join(sections["Tweed concession area"])
        if (not all(x in area for x in ("%", "Tweed River", "Cobaki Creek", "Fingal Head"))
                or "Pensioner Concession Card" not in " ".join(sections[HEADINGS[topic][0]])
                or "Seniors Cards" not in " ".join(sections["Cards that do not qualify"])):
            raise ValueError("missing boundary or card wording")
    return result


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("topic", choices=PAGES, nargs="?", help="omit for both pages")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        rows = []
        for topic in ([args.topic] if args.topic else PAGES):
            url = PAGES[topic]
            page = nzfetch.fetch_text(url, allowed_hosts={"www.nsw.gov.au"}, timeout=15, max_bytes=500000)
            rows.append(parse(page, topic, datetime.now(ZoneInfo("Australia/Sydney")).date()))
        meta = provenance(rows[0]["source_url"], OWNER, licence=CREDIT)
        meta.update(currency="AUD", timezone="Australia/Sydney", notice=NOTICE, total=len(PAGES),
                    returned=len(rows), paging_complete=True, sources=PAGES)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Australia/Sydney time zone"
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify {url}: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, CREDIT)
        print("{returned}/{total} pages | AUD | NSW local dates | retrieved {retrieved_at}".format(**m))
        print(NOTICE)
        for row in data["results"]:
            print(row["source_url"], "updated", row["page_modified"], row["warning"] or "")
            for title, items in row["sections"].items():
                print(title)
                for item in items:
                    print("  ", item)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
