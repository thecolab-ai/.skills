#!/usr/bin/env python3
"""Read one search page of NDIS Commission enforcement actions."""
import unicodedata
import argparse
from datetime import date, datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, parse_qsl, urlencode, urljoin, urlsplit
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "NDIS Quality and Safeguards Commission"
URL = "https://www.ndiscommission.gov.au/compliance-and-enforcement-actions"
LICENCE = "© Commonwealth of Australia. CC BY 4.0 AU with exclusions."
NOTICE = ("Published headings only. Read full entries for scope, conditions and effective times. "
          "Time zone unspecified in headings. Entries may repeat or change. Publication may be incomplete. "
          "Identity, registration, safety and changes after the data date are unknown.")
MONTHS = "January February March April May June July August September October November December".split()
SIZE = 10
EMPTY_MESSAGE = ("No enforcement actions were found matching this search. "
                 "Try broadening your search or removing filters.")


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def same_request(url, final):
    requested, actual = urlsplit(url), urlsplit(final)
    return (actual.scheme == "https" and actual.netloc.lower() in {requested.netloc, requested.netloc + ":443"}
            and actual.path.rstrip("/") == requested.path.rstrip("/")
            and sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            == sorted(parse_qsl(requested.query, keep_blank_values=True, errors="strict")))


def fetch_text(url, **opts):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **opts)
    if not same_request(url, final):
        raise ValueError("Redirect changed the requested page or search")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--abn", help="11 digits, optional spaces")
    group.add_argument("--name", help="Single name fragment")
    parser.add_argument("--page", type=int, default=1, help="Starting at 1")
    parser.add_argument("--details", action="store_true", help="Include published location and action text")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.page < 1:
        raise InvalidInput("Use a positive page number")
    if args.abn is not None:
        query = re.sub(r"\s+", "", args.abn)
        if not re.fullmatch("[0-9]{11}", query):
            raise InvalidInput("Provide an eleven-digit ABN")
    else:
        query = unicodedata.normalize("NFC", args.name.strip())
        # The Commission searches straight and curly apostrophes separately,
        # even at the end of a fragment. Preserve both in the request.
        if len(query) >= 2 and (query[0], query[-1]) in [('"', '"'), ('“', '”'), ('‘', '’')]:
            query = query[1:-1]
        query = re.sub("[-\u2010-\u2015\u2212]", "-", query)
        query = query.replace("‘", "'")
        if not re.fullmatch(r"[\w'.’-]{1,128}", query) or not any(c.isalpha() for c in plain(query)):
            raise InvalidInput("Search a single name fragment containing a letter")
    return query, args.page, args.abn is not None, args.details


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


class Description(HTMLParser):
    """Read only the action text, including nested paragraphs and divs."""
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.found = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "div" and dict(attrs).get("class") == "provider__description":
            if self.found:
                raise ValueError("ambiguous action description")
            self.found = True
            self.depth = 1
        elif self.depth:
            if tag == "div":
                self.depth += 1
            if tag in ("p", "div", "br", "li", "tr", "td"):
                self.parts.append("\n")
            if tag in ("script", "style"):
                raise ValueError("unexpected markup in action description")

    def handle_endtag(self, tag):
        if self.depth and tag in ("p", "div", "li", "tr", "td"):
            self.parts.append("\n")
        if self.depth and tag == "div":
            self.depth -= 1

    def handle_data(self, data):
        if self.depth:
            self.parts.append(data)

    def read(self, block):
        self.feed(block)
        self.close()
        if self.depth:
            raise ValueError("incomplete action description")
        lines = (" ".join(line.split()) for line in "".join(self.parts).splitlines())
        return "\n".join(line for line in lines if line) or None


def record(block, query, by_abn, position, details):
    if not re.match(r'<article class="node node--type-er-[^"]+">', block):
        raise ValueError("unrecognised action article")
    title, = re.findall(r'<h3 class="provider__title">(.*?)</h3>', block, re.S)
    label, = re.findall(r'<div class="provider__status">(.*?)</div>', block, re.S)
    name, heading = clean(title), clean(label)
    if "\ufffd" in block or not name or not re.fullmatch(r"(?:In force|No longer in force): .+ - from .+\b\d{4}", heading):
        raise ValueError("unrecognised name or enforcement heading")
    numbers = re.findall(r'<h4 class="provider__abn--number">(.*?)</h4>', block, re.S)
    abn = None
    if numbers or "provider__abn--" in block:
        value, = numbers
        abn = clean(value).replace(" ", "")
        if not re.fullmatch("[0-9]{11}", abn):
            raise ValueError("unrecognised ABN")
    if (by_abn and query != abn) or (not by_abn and plain(query) not in plain(name)):
        raise ValueError("source returned a different name or ABN")
    row = dict(position=position, published_name=name, abn=abn, action_heading=heading)
    if details:
        location = re.search(r'<h4 class="provider__location">(.*?)</h4>', block, re.S)
        row["published_location"] = (clean(location[1]) or None) if location else None
        row["action_description"] = Description().read(block)
    return row


def parse(text, query, page, by_abn, today, details):
    if not text.rstrip().endswith("</html>"):
        raise ValueError("incomplete search page")
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", text, re.S)
    # The Commission inserts these comments throughout the live search form.
    main = main.replace("<!-- nosa/wcf -->", "")
    echo, = re.findall(r'<input name="prov"[^>]* value="([^"]*)"', main)
    if html.unescape(echo) != query:
        raise ValueError("search term not confirmed")
    blocks = re.findall(r"<article\b[^>]*>.*?</article>", main, re.S)
    if len(blocks) != main.count('<div class="views-row">') or len(blocks) != main.count("<article"):
        raise ValueError("incomplete action entries")
    if 'class="view-empty"' in main:
        visible = re.sub(r"<!--.*?-->|<(script|template|style)\b.*?</\1>", "", text, flags=re.I | re.S)
        panel, = re.findall(r"<main\b[^>]*>(.*?)</main>", visible, re.S)
        if 'class="view-empty"' not in panel or 'name="prov"' not in panel:
            raise ValueError("hidden empty search panel")
        messages = re.findall(r'<div class="view-empty">(.*?)</div>', main, re.S)
        if (not blocks and "\ufffd" not in text and "Showing " not in main and main.count('class="view-empty"') == 1
                and not re.search(r"""<!--|<script|pager__""", main, re.I)
                and not re.search(r"""\brel\s*=\s*['"]?next\b""", visible, re.I)
                and not re.search(r"unavailable|unable to load|maintenance", clean(main), re.I)
                and len(messages) == 1 and " ".join(messages[0].split()) == EMPTY_MESSAGE):
            if page > 1:
                raise InvalidInput("Page outside search results")
            return None, 0, [], []
        raise ValueError("conflicting search results")
    (lo, hi, total), = re.findall(r"Showing ([\d,]+)-([\d,]+) of ([\d,]+) enforcement actions", main)
    lo, hi, total = [int(x.replace(",", "")) for x in (lo, hi, total)]
    if not blocks or lo != (page - 1) * SIZE + 1 or hi != min(page * SIZE, total) or len(blocks) != hi - lo + 1:
        raise ValueError("inconsistent page range or count")
    links = re.findall(r'<a href="([^"]+)"[^>]* rel="next"', main)
    if hi < total:
        link, = links
        target = urlsplit(urljoin(URL, html.unescape(link)))
        params = parse_qs(target.query, keep_blank_values=True)
        if (not same_request(URL, target._replace(query="").geturl())
                or params.get("page") != [str(page)] or params.get("prov") != [query]
                or ("title" in params and not by_abn and params["title"] != [query])
                or ("abn" in params and by_abn and params["abn"] != [query])):
            raise ValueError("inconsistent next page")
    elif re.search(r"""\brel\s*=\s*['"]?next\b""", main, re.I):
        raise ValueError("unexpected next page")
    (day, month, year), = re.findall(r"Data last updated: (\d{1,2}) ([A-Za-z]+) (\d{4})<", main)
    stamp = date(int(year), MONTHS.index(month) + 1, int(day))
    if stamp > today:
        raise ValueError("future data date")
    rows, skipped = [], []
    for position, block in enumerate(blocks, lo):
        try:
            rows.append(record(block, query, by_abn, position, details))
        except ValueError as exc:
            title = re.search(r'<h3 class="provider__title">(.*?)</h3>', block, re.S)
            label = clean(title[1]) if title else "unknown name"
            skipped.append(f"#{position} {label} ({exc})")
    if not rows:
        raise ValueError("no verifiable actions on populated page")
    return stamp, total, rows, skipped


def run(argv):
    url = URL
    try:
        query, page, by_abn, details = arguments(argv)
        url += "?" + urlencode({"prov": query, "page": page-1})
        text = fetch_text(url, allowed_hosts={"www.ndiscommission.gov.au"}, timeout=20, max_bytes=1500000)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        stamp, total, rows, skipped = parse(text, query, page, by_abn, today, details)
        last = page * SIZE >= total
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp.isoformat() if stamp else None)
        meta.update(page=page, total=total, returned=len(rows), partial=total > len(rows), paging_finished=last,
                    next_page=None if last else page+1, skipped_count=len(skipped), skipped=skipped,
                    warning=NOTICE.removeprefix("Published headings only. ") if details else NOTICE)
        if skipped:
            meta["warning"] += f" Skipped {len(skipped)} action(s) " + ", ".join(skipped)
        if not rows:
            meta["warning"] += " None listed. Enforcement and registration status unknown."
        elif (today - stamp).days > 14:
            meta["warning"] += " Data over 14 days old. Check for newer actions."
        return result_envelope(rows, meta)
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify Commission action search. {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, LICENCE)
        print("Data updated", meta.get("latest_data") or "unknown", "retrieved", meta["retrieved_at"])
        print("Page", meta["page"], "·", meta["returned"], "of", meta["total"], "· next", meta["next_page"] or "none")
        print(meta["warning"])
        for row in data["results"]:
            print(row["position"], row["published_name"], "· ABN", row["abn"] or "unknown", "·", row["action_heading"])
            if "action_description" in row:
                print(row["published_location"] or "Location unknown")
                print(row["action_description"] or "Description unavailable")
        print(meta["source_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
