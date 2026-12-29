#!/usr/bin/env python3
"""Read the current monthly specials published by Gelato Messina Australia."""
import argparse
from collections import Counter
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import streamed_panel, visible_html

HOST = "specials.gelatomessina.com"
URL = f"https://{HOST}/current-specials"
ZONE = "Australia/Sydney"
NOTE = ("Rotation dates only. Store stock, individual release times and changeover hour unknown. "
        "Flavour components are not a full ingredient or allergen list.")


def age_warning(days):
    return " This rotation has ended. Current specials unknown." if days > 0 else ""


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def rotation(page, header, today):
    # The visible period omits years. Match both endpoints to the page's
    # embedded calendar dates, including rotations spanning New Year.
    ranges = re.findall(r'"startISO":"([0-9-]+)","endISO":"([0-9-]+)"', page.replace(r'\"', '"'))
    if len(ranges) != 1:
        raise ValueError("Missing or ambiguous rotation")
    start, end = map(date.fromisoformat, ranges[0])
    label = f"Available from {start.day} {start:%B} til {end.day} {end:%B}"
    if label not in clean(header) or start >= end:
        raise ValueError("Rotation dates disagree")
    if today < start:
        raise ValueError(f"Outside the published rotation {start} to {end}. Current specials unknown")
    return start.isoformat(), end.isoformat()


def flavour(card):
    anchor, = re.findall(r'<a\b[^>]*>', card)
    path, = re.findall(r'href="(/specials/[a-z0-9-]+)"', anchor)
    label, = re.findall(r'aria-label="View ([^"]+)"', anchor)
    heading, = re.findall(r'<h3\b[^>]*>(.*?)</h3>', card, re.S)
    name = clean(heading)
    details = [clean(p) for p in re.findall(r'<p\b[^>]*>(.*?)</p>', card, re.S)]
    if not name or clean(label) != name or not details or not all(details) or "\ufffd" in clean(card):
        raise ValueError("Missing or inconsistent flavour details")
    if re.search(r'<(?:s|del|strike)\b|<[^>]*\shidden\b|display\s*:\s*none'
                 r'|visibility\s*:\s*(?:hidden|collapse)|text-decoration(?:-line)?\s*:[^";>]*line-through',
                 card, re.I):
        raise ValueError("Hidden or withdrawn details")
    components = [v.strip() for v in details[0].split("·")]
    if not all(components):
        raise ValueError("Missing flavour component")
    counter = "Made to order" in clean(card)
    if counter and len(details) == 1:
        raise ValueError("Missing made-to-order conditions")
    return dict(name=name, url=f"https://{HOST}{path}", components=components,
                made_to_order_label=counter, notes=details[1:])


def parse(page, today):
    metadata = visible_html(page, keep_scripts=True)
    if "</html>" not in metadata or re.search(r"""\brel\s*=\s*['"]?next\b|>\s*Load more""", metadata, re.I):
        raise ValueError("Incomplete specials page")
    if f'<link rel="canonical" href="{URL}"' not in metadata:
        raise ValueError("Unexpected specials URL")
    # Next.js may stream the menu separately from its loading placeholder.
    # Require the matching boundary instruction without executing any scripts.
    panel = None
    if 'class="route-loader"' in metadata:
        panel = streamed_panel(page)
        if panel is None:
            raise ValueError("Incomplete streamed specials")
    visible = visible_html(page, retain_hidden=panel)
    if re.search(r"""\brel\s*=\s*['"]?next\b|>\s*Load more""", visible, re.I):
        raise ValueError("Paginated specials page")
    main, = [s for s in re.findall(r"<section\b[^>]*>.*?</section>", visible, re.S)
             if "Available from" in s]
    start, end = rotation(metadata, main.split("<article", 1)[0], today)
    cards = re.findall(r"<article\b[^>]*>.*?</article>", main, re.S)
    # Check count independently against the server's data for the grid.
    if (not cards or len(cards) != main.count("<article") or len(cards) != main.count("</article>")
            or len(cards) != metadata.count(r'\"special\":{')):
        raise ValueError("Missing or incomplete specials grid")
    rows, skipped = [], []
    paths = Counter(re.findall(r'href="(/specials/[^"]+)"', main))
    for pos, card in enumerate(cards, 1):
        try:
            row = flavour(card)
            if paths[row["url"].removeprefix("https://" + HOST)] != 1:
                raise ValueError("Repeated flavour link")
            rows.append(row)
        except ValueError as exc:
            titles = re.findall(r'<h3\b[^>]*>(.*?)</h3>', card, re.S)
            skipped.append(dict(position=pos, name=clean(titles[0]) if len(titles) == 1 else None,
                                reason=str(exc)))
    if skipped and not rows:
        raise ValueError("No verifiable specials")
    meta = provenance(URL, "Gelato Messina", latest_data=f"{start}/{end}")
    meta.update(rotation_start=start, rotation_end=end, total=len(cards), returned=len(rows),
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                paging_complete=True, note=NOTE + age_warning((today - date.fromisoformat(end)).days))
    return result_envelope(rows, meta)


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=12, max_bytes=1_000_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested resource")
    return raw.decode("utf-8-sig")


def lookup(argv):
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--json", action="store_true")
        parser.parse_args(argv)
        page = fetch(URL)
        return parse(page, datetime.now(ZoneInfo(ZONE)).date())
    except (ValueError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify specials: "}
        return error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, "Gelato Messina"),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print("Gelato Messina", m["rotation_start"], "to", m["rotation_end"], "•", m["returned"], "of", m["total"])
        print(m["note"])
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], m["skipped"])
        for row in data["results"]:
            print(row["name"], "•", " · ".join(row["components"]))
            if row["made_to_order_label"]:
                print("Made to order")
            for note in row["notes"]:
                print(note)
            print(row["url"])
        print(URL, "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
