#!/usr/bin/env python3
"""Read the Australian 7-Eleven in-store offer cards with their conditions."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import unstruck_prices, visible_html

OWNER = "7-Eleven Australia Pty Ltd"
URL = "https://www.7eleven.com.au/offers.html"
RIGHTS = "Personal use in Australia only. All rights reserved."
NOTE = ("Current offers in-store cards only. Start and update dates unknown. "
        "Check conditions and local store availability. No exact expiry time published.")


class Invalid(Exception):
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


def text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def parse(page, today, skipped=None):
    page = visible_html(page, prices=True)
    unstruck_prices(page)
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if ("</html>" not in page
            or re.search(r"""<a\b[^>]*\shref\s*=\s*["']?[^"'<>\s]*(?:(?:[?&]|&amp;)paged?=|/page/)\d+""", page, re.I)
            or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\bnext\b|next\b)""", page, re.I)):
        raise ValueError("Incomplete offers page")
    section, = re.findall(r'<h2\b[^>]*>\s*Current offers in-store\s*</h2>(.*?)'
                          r'<h2\b[^>]*>\s*New in-store\s*</h2>', page, re.S)
    blocks = section.split('<div class="se-tiles__tile ')[1:]
    if not blocks and re.fullmatch(r"\s*<section>\s*</section>\s*", section):
        return []
    if (not blocks or re.search(r'load more|show more|pagination', section, re.I)
            or section.count("se-tiles__truncated") > len(blocks)
            or section.count("data-offer-tile-termsandconditions") > len(blocks)):
        raise ValueError("Unverified offer card count")
    rows = []
    # A repeated modal ID makes the terms ambiguous even for the first card.
    ids = Counter(re.findall(r'<aside id="(\d+)"', section))
    for index, block in enumerate(blocks, 1):
        items = re.findall(r'<p class="se-tiles__truncated">(.*?)</p>', block, re.S)
        item = text(items[0]) if len(items) == 1 else ""
        try:
            row, key = parse_card(block, item, today)
            if ids[key] != 1:
                raise ValueError("Repeated offer ID")
        except ValueError:
            skipped.append(item or f"card {index}")
            continue
        rows.append(row)
    if not rows:
        raise ValueError("No verifiable offer cards: " + ", ".join(skipped))
    return rows


def parse_card(block, item, today):
    heading, = re.findall(r'<h[34] class="se-tiles__link">(.*?)</h[34]>', block, re.S)
    target, = re.findall(r'data-modal-target="(\d+)"', block)
    key, body = single_modal(block)
    if (key != target or not item or "\ufffd" in html.unescape(block) or not re.search(r"\$\d", text(heading))
            or block.count("data-offer-tile-termsandconditions") != 1):
        raise ValueError("Unverified offer or conditions")
    paragraphs = [text(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S)]
    if not paragraphs or " ".join(paragraphs) != text(body) or not all(paragraphs):
        raise ValueError("Missing or incomplete conditions")
    raw, = re.findall(r"\bValid to (\d\d\.\d\d\.\d{4})\b", text(body), re.I)
    end = datetime.strptime(raw, "%d.%m.%Y").date()
    return dict(item=item, offer=text(heading), conditions=paragraphs,
                valid_to=end.isoformat(), past_end_date_in_sydney=today > end), key


def single_modal(block):
    modal, = re.findall(r'<aside id="(\d+)"[^>]*>.*?</button>(.*?)</aside>', block, re.S)
    return modal


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("match", nargs="?", help="Substring of item or offer label")
    parser.add_argument("--conditions", action="store_true", help="Also search conditions, including exclusions")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        term = plain(args.match)
        if args.match is not None and not term:
            raise Invalid("Enter an item or offer fragment")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=["www.7eleven.com.au"],
                                             timeout=15, max_bytes=1_000_000, expect_json=False)
        if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Redirect changed the requested page")
        page = body.decode("utf-8")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        skipped = []
        rows = parse(page, today, skipped)
        meta.update(total=len(rows) + len(skipped), paging_complete=True, currency="AUD", note=NOTE,
                    sydney_date=today.isoformat(), timezone="Australia/Sydney")
        results = [r for r in rows if term in plain(r["item"]) or term in plain(r["offer"])
                   or args.conditions and any(term in plain(p) for p in r["conditions"])]
        if args.conditions:
            meta["note"] += " Matches include conditions and may describe exclusions."
        if skipped:
            meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
            warning = f"Skipped {len(skipped)} unverifiable cards: " + ", ".join(skipped)
            meta["note"] += " " + warning
            if not results:
                return error_envelope(6, warning, meta)
        if not rows:
            meta["partial"] = True
            meta["note"] += " No current offers listed in this section. Coverage and availability unknown."
        elif not results:
            raise Invalid("No matching in-store card. Other offers unknown.")
        meta["returned"] = len(results)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        return error_envelope(6, f"Could not verify offer cards: {exc}", meta)


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(OWNER, URL, "retrieved", m["retrieved_at"], RIGHTS)
        print(m["returned"], "of", m["total"], "AUD", m["note"])
        print("Australia/Sydney date", m["sydney_date"])
        for row in data["results"]:
            print(row["item"], row["offer"], "Valid to", row["valid_to"],
                  "(past in Sydney)" if row["past_end_date_in_sydney"] else "")
            print(*row["conditions"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
