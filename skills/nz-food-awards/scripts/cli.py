#!/usr/bin/env python3
"""Find 2026 New Zealand Food Awards recipients and finalists."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.foodawards.co.nz"
SOURCE = "https://" + HOST + "/2026"
OWNER = "New Zealand Food Awards (Massey University)"
NOTE = ("Historical 2026 results. Only finalist listings show categories. "
        "Repeated entries can appear under multiple awards. Page update unknown.")
MEDALS = {"Gold Winners": 11, "Silver Recipients": 8, "Bronze Recipients": 8}
TALENT = "Emerging Talent: Food Science and Technology"
CATEGORIES = {
    "Artisan Award": 10, "Beverage Award": 8, "Chilled/Frozen (Coolchain) Award": 13,
    TALENT: 3, "Health & Wellbeing Award": 5, "Manufacturing & Foodservice Ingredient Award": 2,
    "Pantry Award": 13, "Primary Sector Award": 5, "Product Lifetime Achievement Award": 3,
    "Technical Innovation Award": 6,
}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def matches(term, value):
    value = plain(value)
    if term in value:
        return True

    def normalise(text):
        return " ".join(re.sub(r"\band\b|&", " & ", text.replace("®", "")).split())

    # Treat a standalone conjunction as equivalent to an ampersand.
    # A literal ® must never turn into an empty substring matching every row.
    query = normalise(term)
    return bool(query) and query in normalise(value)


def parse(page):
    if (f'rel="canonical" href="{SOURCE}"' not in page or "</html>" not in page
            or re.search(r"""rel\s*=\s*['"]?next\b|>Load more<""", page, re.I)):
        raise ValueError("Missing or incomplete 2026 results page")
    parts = re.split(r'<h[123]\b[^>]*>(.*?)</h[123]>', page, flags=re.S)
    sections = []
    for heading, body in zip(parts[1::2], parts[2::2]):
        title, _, sponsor = clean(heading).partition(" - Sponsored by ")
        if "\ufffd" in sponsor:
            raise ValueError("Damaged category sponsor")
        sections.append((title, body, sponsor or None))
    titles = [title for title, _, _ in sections]
    end = titles.index("A symbol of food and beverage innovation, sustainability and excellence")
    if (titles[:2] != ["Winners", "Supreme Award Winner"] or
            titles[3:end] != [*MEDALS, "Finalists", *CATEGORIES]):
        raise ValueError("Award headings changed")
    rows, skipped = [], []

    def add(award, entry, org, category=None, sponsor=None, label=None):
        row = dict(award=award, entry=entry, organisation=org, category=category, category_sponsor=sponsor)
        if not entry or not org or "\ufffd" in entry + org or row in rows:
            skipped.append(dict(award=award, category=category, name=label or entry or org or award,
                                reason="Missing, damaged or duplicate listing"))
        else:
            rows.append(row)

    orgs = re.findall(r'<p\b[^>]*><strong>(.*?)</strong></p>', sections[2][1], re.S)
    add("supreme", titles[2], clean(orgs[0]) if len(orgs) == 1 else "")
    for title, body, sponsor in sections[3:end]:
        if title in MEDALS:
            # Keep each title with its own subtitle even if a field is missing.
            cards = body.split('class="image-title-wrapper"')[1:]
            if len(cards) != MEDALS[title]:
                raise ValueError("Medal card layout or count changed")
            for pos, card in enumerate(cards, 1):
                fields = re.findall(r'<div class="image-(title|subtitle) sqs-cdk-dynamic-text"[^>]*>(.*?)</div>',
                                    card, re.S)
                valid = [field for field, _ in fields] == ["title", "subtitle"]
                entry = clean(fields[0][1]) if fields and fields[0][0] == "title" else ""
                org = clean(fields[1][1]) if valid else ""
                add(title.split()[0].lower(), entry, org, label=entry or org or f"{title} #{pos}")
        elif title in CATEGORIES:
            lines = [clean(p) for p in re.findall(r'<p\b[^>]*>(.*?)</p>', body, re.S)]
            if sum(bool(line) for line in lines) != CATEGORIES[title]:
                raise ValueError("Finalist count changed for " + title)
            for line in filter(bool, lines):
                left, _, right = line.partition(" – ")
                entry, org = (left, right) if title == TALENT else (right, left)
                add("finalist", entry, org, title, sponsor, line)
    if not rows:
        raise ValueError("No verifiable award listings")
    return rows, skipped


def fetch():
    body, _, final = nzfetch.fetch_bytes(SOURCE, allowed_hosts={HOST}, timeout=15,
                                         max_bytes=2_000_000, expect_json=False)
    if final.rstrip("/") != SOURCE:
        raise ValueError("Redirect changed the requested awards page")
    return parse(body.decode("utf-8"))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--award", choices=["supreme", "gold", "silver", "bronze", "finalist"])
    parser.add_argument("--search", help="part of entry or organisation")
    parser.add_argument("--category", help="part of finalist category")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(SOURCE, OWNER, latest_data="2026")

    try:
        args = parser.parse_args(argv)
        for text in (args.search, args.category):
            if text is not None and not plain(text):
                raise InputError("Supply non-empty search terms")
        if args.category and args.award not in (None, "finalist"):
            raise InputError("Categories are only given for finalists")
        term = plain(args.search)
        category = plain(args.category)
        all_rows, skipped = fetch()
        rows = [r for r in all_rows if (not args.award or r["award"] == args.award)
                and matches(category, r["category"])
                and (matches(term, r["entry"]) or matches(term, r["organisation"]))]
        info = dict(meta(), total=len(rows), listed=len(all_rows) + len(skipped), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, note=NOTE, updated_at=None)
        if not rows:
            if skipped:
                return error_envelope(6, "Cannot verify a match in partial awards data", info)
            raise InputError("No matching 2026 listing")
        return result_envelope(rows, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify 2026 awards: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], SOURCE, file=sys.stderr)
    else:
        info = data["meta"]
        print(OWNER, f"{info['total']} of {info['listed']} listings")
        print(NOTE)
        if info["partial"]:
            print("Skipped", info["skipped_count"], ", ".join(s["name"] for s in info["skipped"]))
        for row in data["results"]:
            print(row["award"], row["entry"], row["organisation"], row["category"] or "category unlisted",
                  sep=" | ")
            if row["category_sponsor"]:
                print("  Category sponsor", row["category_sponsor"])
        print(SOURCE, "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
