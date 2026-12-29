#!/usr/bin/env python3
"""Read ACCC consumer product bans or mandatory standard listings."""
import unicodedata
import argparse
from collections import Counter
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.productsafety.gov.au"
ROOT = "https://" + HOST
OWNER = "Australian Competition and Consumer Commission"
LICENCE = "Source: ACCC © Commonwealth of Australia. Based on ACCC data, CC BY 4.0 with exceptions."
LISTS = {"bans": ("ban", "222", "/business/find-banned-products"),
         "standards": ("standard", "219", "/business/search-mandatory-standards")}
NOTE = ("ACCC listing pages include overviews. No publication or effective dates in the list. "
        "Check each link for product scope and exceptions. Applicability and safety unknown.")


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


class SearchInputs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.queries = []
        self.paged = False

    def handle_starttag(self, tag, attrs):
        if "next" in (dict(attrs).get("rel") or "").lower().split():
            self.paged = True
        if tag == "input" and ("name", "query") in attrs:
            self.queries.append(dict(attrs).get("value", ""))


def parse(data, kind, path, query=""):
    commands = json.loads(data)
    if not isinstance(commands, list) or any(
            not isinstance(c, dict) or c.get("command") in ("error", "redirect", "alert") for c in commands):
        raise ValueError("Expected AJAX commands")
    page, = [c["data"] for c in commands if c.get("command") == "insert"
             and isinstance(c.get("data"), str) and "listing-search-psa-" + kind in c["data"]]
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    # The CLI requests the entire view. A filtered empty view cannot establish that it is empty.
    inputs = SearchInputs()
    inputs.feed(page)
    inputs.close()
    echoes = inputs.queries
    if re.search(r"\b(?:service unavailable|under maintenance|unable to load)\b", page, re.I):
        raise ValueError("ACCC listing unavailable")
    if ((echoes or query) and echoes != [query]) or re.search(r"<input\b[^>]*\schecked\b", page, re.I):
        raise ValueError("Unexpected ACCC search filter")
    if inputs.paged:
        raise ValueError("Paged ACCC listing")
    if 'class="view-empty"' in page:
        # The published help list has two closing ul tags.
        if (len(echoes) != 1 or page.count('class="view-empty"') != 1
                or not re.search(r'<div class="[^"]*\blisting-search-psa-' + kind + r'\b[^"]*">', page)
                or not re.search(r'<div class="view-empty">\s*<h4>Your search didn’t return any results\.</h4>'
                                 r'\s*<p>You can:</p>\s*<ul>.*?</ul>\s*</ul>\s*</div>\s*</form>\s*</div>\s*$', page, re.S)
                or re.search(r"card-wrapper|data_url=|items shown|lazy-views-placeholder"
                             r"|unavailable|maintenance|unable to load", page, re.I)):
            raise ValueError("Unverified empty ACCC view")
        return [], []
    (shown, total), = re.findall(r"\b1\s*-\s*(\d+) of (\d+) items shown", page)
    if (not total or shown != total or "lazy-views-placeholder" in page
            or not re.search(r"</form>\s*</div>\s*$", page)):
        raise ValueError("Incomplete or paged listing")
    cards = re.split(r'<div\s+class="card-wrapper\s+[^"]*">', page)[1:]
    if len(cards) != int(total) or not cards:
        raise ValueError("Card count differs from published total")
    rows, skipped = [], []
    for i, card in enumerate(cards, 1):
        title = ""
        try:
            heading, = re.findall(r"<h2>(.*?)</h2>", card, re.S)
            title = clean(heading)
            link, = re.findall(r'data_url="([^"]+)"', card)
            summary, = re.findall(r'field--name-field-psa-summary [^"]*">(.*?)</div>', card, re.S)
            hazards = [clean(h) for h in re.findall(r'<a [^>]*class="js-terms-badge-a"[^>]*>(.*?)</a>', card, re.S)]
            if (not title or not clean(summary) or not re.fullmatch(path + r"/[a-z0-9-]+(?:/[a-z0-9-]+)*", link)
                    or f'href="{link}"' not in card or len(hazards) != card.count("terms-badge field__item")
                    or ("field--name-field-psa-hazard" in card and not hazards) or not all(hazards)):
                raise ValueError("Invalid card")
            rows.append(dict(title=title, url=ROOT + link, summary=clean(summary), hazards=hazards))
        except ValueError:
            skipped.append(f"#{i} {title}".strip())
    counts = Counter(r["url"] for r in rows)
    skipped.extend("Duplicate " + r["title"] + " " + r["url"] for r in rows if counts[r["url"]] > 1)
    rows = [r for r in rows if counts[r["url"]] == 1]
    if not rows:
        raise ValueError("Unreadable listing or duplicate links")
    return rows, skipped


def plural(word):
    return word[:-1] + "ies" if re.search(r"[^aeiou]y$", word) else word + "s"


def matches(row, term):
    title = plain(row["title"])
    if term in title or any(term in plain(s) for s in (row["summary"], *row["hazards"])):
        return True
    # Allow intervening title words, e.g. "button and coin batteries".
    # Keep fragments out of unrelated words when widening a phrase search.
    words = term.split()
    tokens = set(re.findall(r"\w+", title))
    if len(words) < 2:
        return False
    plurals = {plural(token) for token in tokens}
    return all(w in tokens or plural(w) in tokens or w in plurals for w in words)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("listing", metavar="bans|standards", choices=LISTS)
    parser.add_argument("--find", help="Fragment in title, summary or hazards, or all words in the title")
    parser.add_argument("--json", action="store_true")
    url = ROOT + LISTS["bans"][2]
    try:
        args = parser.parse_args(argv)
        kind, node, path = LISTS[args.listing]
        url = ROOT + path
        term = plain(args.find)
        if args.find is not None and not term:
            raise Invalid("Enter nonblank search text")
        api = (ROOT + "/views/ajax?view_name=psa_listing_search&view_display_id=listing_search_hazards_filter"
               f"&view_args=psa_{kind}&view_path=/node/{node}&layout=full_width&_drupal_ajax=1&_wrapper_format=drupal_ajax")
        data, _, final = nzfetch.fetch_bytes(api, timeout=16, max_bytes=2000000, allowed_hosts=[HOST],
                                           headers={"X-Requested-With": "XMLHttpRequest"})
        expected, actual = urlsplit(api), urlsplit(final)
        if (actual[:3] != expected[:3]
                or sorted(parse_qsl(actual.query, keep_blank_values=True))
                != sorted(parse_qsl(expected.query, keep_blank_values=True))):
            raise ValueError("Unexpected listing redirect")
        rows, skipped = parse(data, kind, path)
        selected = [r for r in rows if matches(r, term)]
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(listing=args.listing, listed=len(rows)+len(skipped), skipped=skipped, skipped_count=len(skipped),
                    partial=bool(skipped), paging_complete=True, total=len(selected), returned=len(selected), warning=NOTE)
        if not rows:
            meta["warning"] += " None listed. Applicability and safety unknown."
        elif not selected:
            if skipped:
                return error_envelope(6, "No readable match. Some entries could not be checked.", meta)
            return error_envelope(2, "No match in this list. Applicability and safety unknown.", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 6 if isinstance(exc, nzfetch.UnexpectedReply) else 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Could not verify ACCC listing. {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", ""), m["source_url"], file=sys.stderr)
    else:
        print("{listing} | {returned}/{listed} listings | retrieved {retrieved_at}".format(**m))
        print(m["warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(r["title"], r["summary"], "Hazards listed: " + (", ".join(r["hazards"]) or "unspecified"), r["url"], sep="\n")
        print(LICENCE, m["source_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
