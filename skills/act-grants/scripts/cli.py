#!/usr/bin/env python3
"""Read the ACT Government funding and support directory."""
import argparse
import unicodedata
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

HOST = "www.act.gov.au"
URL = "https://" + HOST + "/money-and-tax/grants-funding-and-incentives"
OWNER = "ACT Government"
RIGHTS = ("© Australian Capital Territory. CC BY 4.0 unless otherwise stated. "
          "creativecommons.org/licenses/by/4.0/ Filtered and reformatted.")
ZONE = "Australia/Sydney"
STATES = ("open", "ongoing", "closed")
NOTE = ("Directory labels only. The page date may differ from individual notices. Status may be stale. "
        "Check each linked notice for eligibility, benefits and deadlines, especially midnight labels. "
        "Dollar amounts assumed AUD, times assumed Canberra local (AEST/AEDT).")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def fields(card, name):
    # Some tags omit the closing span and end at the surrounding div.
    values = re.findall(r'<span class="' + name + r'">([^<]+)</(?:span|div)>', card)
    if not values or not all(clean(v) for v in values) or len(values) != card.count(f'class="{name}"'):
        raise ValueError(f"Unverified {name} field")
    return [clean(v) for v in values]


def optional(card, name, label):
    if f'class="{name}"' not in card and label not in card:
        return None
    if label not in card:
        raise ValueError("Unexpected benefit or applicant label")
    value, = fields(card, name)
    return value


def entry(card):
    if re.search(r"<(?:s|strike|del)\b|line-through|display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)"
                 r"|\shidden(?=[\s=>])|\ufffd", card, re.I):
        raise ValueError("Withdrawn or unreadable entry")
    if card.count('class="act-search-result__title ') != 1:
        raise ValueError("Missing or repeated program heading")
    status, = fields(card, "status")
    full, = re.findall(r'(<span class="status">.*?)</div>', card, re.S)
    if status.lower() not in STATES:
        raise ValueError("Unknown directory status")
    (url, title), = re.findall(r'<a href="(https://www\.act\.gov\.au/[A-Za-z0-9/_-]+)"[^>]*>(.*?)</a>', card, re.S)
    program, = re.findall(r'<p class="act-h6 act-grant-subtitle search-me">(.*?)</p>', card, re.S)
    # Older cards can go directly from the body opening to the support type.
    body, = re.findall(r'<div class="act-search-result__body">(.*?)<div class="support-type search-me">', card, re.S)
    description = None
    if body.strip():
        summary = re.fullmatch(r'\s*<div class="search-me">\s*<p>(.*?)</p>\s*</div>\s*', body, re.S)
        if not summary or "</div>" in summary[1]:
            raise ValueError("Unexpected description markup")
        description = clean(re.sub(r"</p>|<br\s*/?>", " ", summary[1], flags=re.I))
        if not description:
            raise ValueError("Empty description")
    kind, = re.findall(r'<div class="support-type search-me">(.*?)</div>', card, re.S)
    if not all(clean(s) for s in (title, program, kind)):
        raise ValueError("Missing program name or type")
    return dict(program=clean(program), title=clean(title), description=description,
                listed_status=status, status_label=clean(full),
                support_type=clean(kind), benefit=optional(card, "funding-amount search-me", "What you get:"),
                who_can_apply=optional(card, "who-can-apply search-me", "Who can apply:"),
                audience=fields(card, "support-for search-me"), categories=fields(card, "category"), url=url)


def parse(text, today):
    text = visible_html(text, prices=True, retain_hidden=r'\bclass="act-search-result result"')
    if (f'property="og:url" content="{URL}"' not in text or "</html>" not in text
            or re.search(r"""\brel\s*=\s*['"]?next\b|class="pagination|>\s*Load more""", text, re.I)):
        raise ValueError("Incomplete or paginated funding directory")
    modified, = re.findall(r'property="article:modified_time" content="([^"]+)"', text)
    updated = datetime.fromisoformat(modified).date()
    if updated > today or f"Last updated: {updated.day} {updated:%B %Y}" not in clean(text):
        raise ValueError("Unverified page update date")
    cards = text.split('<div class="act-search-result result"')[1:]
    if not cards or len(cards) != text.count('class="act-search-result__content-container"'):
        raise ValueError("Missing results or changed card layout")
    links = Counter(url for card in cards for url in re.findall(r'<a href="([^"]+)"', card.split("<style>")[0]))
    rows, skipped = [], []
    for pos, raw in enumerate(cards, 1):
        card = raw.split("<style>")[0]
        try:
            row = entry(card)
            if links[row["url"]] > 1:
                raise ValueError("Repeated program URL")
        except ValueError:
            name = re.search(r'<p class="act-h6 act-grant-subtitle search-me">(.*?)</p>', card, re.S)
            title = re.search(r'<a [^>]+>(.*?)</a>', card, re.S)
            label = (clean(name[1]) if name else "") or (clean(title[1]) if title else "")
            skipped.append(dict(position=pos, program=label or f"Entry {pos}"))
            continue
        rows.append(row)
    if not rows:
        raise ValueError("No verifiable programs")
    return rows, skipped, updated


def matches(row, term):
    values = [row["program"], row["title"], row["description"], row["benefit"] or "",
              row["support_type"], row["who_can_apply"] or "",
              *row["categories"], *row["audience"]]
    return any(term in plain(value) for value in values)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_500_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8", "replace")


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--listed", type=plain, choices=STATES, help="published status")
    parser.add_argument("--search", help="part of a title, description, benefit, type, applicant, category or audience")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.search or "")
        if args.search is not None and not term:
            raise Invalid("Blank search")
        text = fetch_text(URL)
        today = today or datetime.now(ZoneInfo(ZONE)).date()
        rows, skipped, updated = parse(text, today)
        selected = [r for r in rows if (not args.listed or args.listed == r["listed_status"].lower())
                    and matches(r, term)]
        note = NOTE
        missing = [r["program"] for r in rows if r["description"] is None
                   and (not args.listed or args.listed == r["listed_status"].lower())]
        if missing:
            note += f" Missing descriptions for {len(missing)} programs. Search coverage is incomplete."
        if any("until" in r["status_label"] for r in selected):
            note += " Directory deadlines unverified. Do not rely on these dates for applications."
        if any(r["url"].endswith("/scholarship-for-allied-health-postgraduate-study") for r in selected):
            note += (" In December 2026 the Allied Health notice said 12 February 2027, while the"
                     " directory showed 17 February. Confirm the deadline with the program.")
        if (today - updated).days > 90:
            note += " Directory page date is over 90 days old."
        meta = provenance(URL, OWNER, licence=RIGHTS, latest_data=updated.isoformat())
        meta.update(total=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                    partial=bool(skipped or missing), missing_descriptions=missing,
                    skipped_count=len(skipped), skipped=skipped, note=note, timezone=ZONE)
        if not selected:
            return error_envelope(6 if meta["partial"] else 2, "No verified match in partial directory" if meta["partial"]
                                  else "No matching ACT directory entry", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify ACT directory: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", ""), file=sys.stderr)
    else:
        print(RIGHTS, URL, "updated", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "entries on one page.", m["note"])
        if m["skipped"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        if m["missing_descriptions"]:
            print("Missing descriptions", m["missing_descriptions"])
        for r in data["results"]:
            print(r["program"], r["title"], r["status_label"], r["url"], sep=" | ")
            print(r["description"] or "Description unavailable")
            print(r["support_type"], ", ".join(r["categories"]), ", ".join(r["audience"]), sep=" | ")
            print("Benefit", r["benefit"] or "unknown", "| who can apply", r["who_can_apply"] or "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
