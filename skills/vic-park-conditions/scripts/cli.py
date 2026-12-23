#!/usr/bin/env python3
"""Read Parks Victoria's published changes of conditions by park or keyword."""
import argparse
import json
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.parks.vic.gov.au/coc-listing"
NOTICE = ("Listing update time unknown. Notices may include past and future dates. "
          "Missing notices cannot confirm access. This is not a live emergency feed.")
CREDIT = "© Parks Victoria 2019. CC BY 4.0 with exceptions."


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(parts):
    return " ".join("".join(parts).split())


class Listing(HTMLParser):
    """The accordion contains more parks than the map. Notice bodies can contain lists."""

    def __init__(self):
        super().__init__()
        self.records = []
        self.anchors = set()
        self.depth = 0
        self.items = 0
        self.finished = False
        self.anchor = None
        self.field = None
        self.name = []
        self.title = []
        self.body = []
        self.links = []

    def finish_notice(self):
        if self.field != "body" or not all(map(clean, (self.name, self.title, self.body))):
            raise ValueError("Incomplete park, title or notice text")
        self.records.append({"park": clean(self.name), "title": clean(self.title), "text": clean(self.body),
                             "links": self.links, "url": URL + "#" + quote(self.anchor)})
        self.title, self.body, self.links = [], [], []
        self.field = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()
        if attrs.get("rel") == "next":
            raise ValueError("Unexpected pagination")
        if tag == "ul" and "search__content-container" in classes:
            if self.depth or self.finished:
                raise ValueError("Duplicate conditions list")
            self.depth = 1
            return
        if not self.depth:
            return
        if tag == "ul":
            self.depth += 1
        if tag == "li":
            self.items += 1
        if tag == "li" and self.depth == 1:
            anchor = attrs.get("id")
            if self.anchor or not anchor or anchor in self.anchors or "item--coc" not in classes:
                raise ValueError("Unexpected or duplicate park entry")
            self.anchor = anchor
            self.anchors.add(anchor)
            self.name = []
        elif tag == "h4" and self.anchor and self.field != "body":
            if self.field or self.name:
                raise ValueError("Repeated park heading")
            self.field = "name"
        elif tag == "h3":
            if self.field == "body":
                self.finish_notice()
            if not self.anchor or self.field or "change-of-conditions__title" not in classes:
                raise ValueError("Unexpected notice heading")
            self.field = "title"
        elif "change-of-conditions__content" in classes and self.field != "body":
            if self.field or not self.title:
                raise ValueError("Missing notice title")
            self.field = "body"
        if self.field == "body":
            if tag in {"p", "div", "br", "li", "tr", "td"}:
                self.body.append(" ")
            if tag == "a" and attrs.get("href"):
                link = urljoin(URL, attrs["href"].strip())
                if urlsplit(link).scheme in {"https", "http"} and link not in self.links:
                    self.links.append(link)

    def handle_data(self, data):
        if self.field:
            getattr(self, self.field).append(data)
        elif self.depth and data.strip():
            raise ValueError("Unrecognised conditions content")

    def handle_endtag(self, tag):
        if not self.depth:
            return
        if tag == "li":
            self.items -= 1
        if tag == "ul":
            self.depth -= 1
            if not self.depth:
                if self.anchor or self.items:
                    raise ValueError("Unfinished park entry")
                self.finished = True
        elif tag == "li" and self.depth == 1:
            self.finish_notice()
            self.anchor = None
        elif (tag, self.field) in (("h4", "name"), ("h3", "title")):
            self.field = None
        elif self.field == "body" and tag in {"p", "div", "li", "tr", "td"}:
            self.body.append(" ")


def parse(page):
    parser = Listing()
    parser.feed(page)
    parser.close()
    if (not parser.finished or not parser.records or not page.rstrip().endswith("</html>")
            or len(parser.anchors) != page.count("item--coc")
            or len(parser.records) != page.count("change-of-conditions__title-text")):
        raise ValueError("Missing or incomplete Parks Victoria conditions list")
    return parser.records


def read(argv):
    meta = provenance(URL, "Parks Victoria", licence=CREDIT)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--park", help="part of a published park name")
    parser.add_argument("--keyword", help="part of a notice title or body")
    parser.add_argument("--limit", type=int, default=20, help="first 1 to 100 matches")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if not 1 <= args.limit <= 100 or any(v is not None and not v.strip() for v in (args.keyword, args.park)):
            raise InputError("Provide non-blank filters and --limit between 1 and 100")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.parks.vic.gov.au"}, timeout=20, max_bytes=4_000_000)
        rows = parse(page)
        park = (args.park or "").strip().casefold()
        keyword = (args.keyword or "").strip().casefold()
        selected = [r for r in rows if park in r["park"].casefold()
                    and (keyword in r["title"].casefold() or keyword in r["text"].casefold())]
        meta.update(source_date=None, note=NOTICE, total=len(rows), parks=len({r["url"] for r in rows}),
                    matched=len(selected), returned=min(args.limit, len(selected)),
                    truncated=len(selected) > args.limit, paging_complete=True, time_zone="Australia/Melbourne")
        if not selected:
            raise InputError("No matching published notice. Access unknown. Check the park name or keyword.")
        return result_envelope(selected[:args.limit], meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Invalid listing: {exc}", meta)


def main(argv):
    output = read(argv)
    m = output["meta"]
    if "--json" in argv:
        print(json.dumps(output, ensure_ascii=False))
    elif "error" in output:
        print(output["error"]["message"], file=sys.stderr)
    else:
        print(f"{CREDIT} | {URL} | retrieved {m['retrieved_at']}\n{NOTICE}")
        print(f"Showing {m['returned']} of {m['matched']} matches from {m['total']} notices for {m['parks']} parks")
        for r in output["results"]:
            print(f"\n{r['park']} | {r['title']}\n{r['text']}\n{r['url']}")
            for link in r["links"]:
                print(link)
    return output.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
