#!/usr/bin/env python3
"""Canonical Python CLI for nz-on-screen-rentals."""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
import re
import unicodedata
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SOURCE_URL = "https://www.nzonscreen.com/nzos-all-titles/"
PUBLISHER = "NZ On Screen (Digital Media Trust)"
LICENCE = "Digital Media Trust and content owners. Personal and educational non-commercial use only."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


HOST = "www.nzonscreen.com"
GROUPS = ["TITLES A - E", "TITLES F - J", "TITLES K - O", "TITLES P - T", "TITLES U - Z"]
REGION = "Available in New Zealand and Australia only."
NOTE = ("Personal and educational non-commercial use only. NZ and Australia catalogue. "
        "Displayed dollar currency, update date, checkout price and actual rental access unknown. "
        "A missing price does not mean free.")


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def fold(text):
    return plain(text)


def film(card):
    if len(re.findall(r"<a\b", card)) != 1 or card.count("</a>") != 1:
        raise ValueError("Incomplete film link")
    # Only associate the film URL with details contained in that link.
    (url, content), = re.findall(r'<a href="([^"]+)"[^>]*>(.*?)</a>', card, re.S)
    if not re.fullmatch(r"https://www\.nzonscreen\.com/videos/[a-z0-9-]+/", url):
        raise ValueError("Unexpected film URL")
    label, info = content.split('<div class="body-3 mt-1 text-primary">')
    _, details_label = label.split('<div class="font-medium">')
    name, other = details_label.split("</div>", 1)
    title = clean(name)
    if not title or "\ufffd" in title:
        raise ValueError("Unreadable title")
    amount = re.fullmatch(r"Rent for (\$[0-9]+\.[0-9]{2})", clean(other))
    if re.search(r"<(?:del|strike|s)\b|line-through", other, re.I):
        amount = None
    details, = re.findall(r"^(.*?)</div>", info, re.S)
    values = [clean(x) for x in re.findall(r"<span\b[^>]*>(.*?)</span>", details, re.S)]
    if not values or clean(details) != " ".join(filter(None, values)):
        raise ValueError("Unexpected film details")
    year = values.pop(0) if re.fullmatch(r"\d{4}", values[0]) else None
    runtime = values.pop(0) if values and re.fullmatch(r"(?:\d+h(?: \d+m)?|\d+m)", values[0]) else None
    tags = [s.strip() for s in values[0].split(",")] if len(values) == 1 else []
    if not tags or not all(tags) or "\ufffd" in values[0] or re.search(r"\d", values[0]):
        raise ValueError("Unrecognised genre list")
    return dict(title=title, year=year, runtime=runtime, genres=tags,
                price_display=amount[1] if amount else None, url=url)


def fetch_page():
    raw, _, final = nzfetch.fetch_bytes(SOURCE_URL, allowed_hosts={HOST},
                                        timeout=18, max_bytes=3000000, expect_json=False)
    if final.split("#", 1)[0].removesuffix("/") != SOURCE_URL.removesuffix("/"):
        raise ValueError("Source redirected to a different listing")
    return raw.decode("utf-8", "replace")


def parse(page):
    page = re.sub(r"<!--.*?(?:-->|\Z)", "", page, flags=re.S)
    if ("</main>" not in page or "</html>" not in page or "</footer>" not in page or re.search(r"""\srel\s*=\s*(?:["'][^"'<>]*\s|["']?)next(?=[\s"'/>])""", page, re.I)
            or "<title>NZOS+ all rental titles | NZ On Screen</title>" not in page):
        raise ValueError("Unexpected or truncated NZOS+ page")
    main, = re.findall(r"<main\b[^>]*>(.*?)<footer\b", page, re.S)
    parts = re.split(r"<h2\b[^>]*>(.*?)</h2>", main, flags=re.S)
    if ([clean(x) for x in parts[1::2]] != ["Films for Rent", *GROUPS] or REGION not in clean(parts[2])
            or re.search(r"load more|next page|[?&]page=", main, re.I)):
        raise ValueError("Changed catalogue headings, region or paging")
    rows, skipped, seen, empty = [], [], set(), []
    for group, body in zip(GROUPS, parts[4::2]):
        if not body.strip():
            empty.append(group)
            continue
        prefix, *cards = body.split('aria-roledescription="slide"')
        if not cards or re.search(r"</?a\b", prefix):
            raise ValueError("Incomplete rental section")
        for pos, card in enumerate(cards, 1):
            if (card.count('<a href="https://www.nzonscreen.com/videos/') > 1
                    or (card.count('<div class="font-medium">') > 1 and card.count("<a ") > 1)):
                raise ValueError("Missing rental slide boundary")
            try:
                row = film(card)
                if row["url"] in seen:
                    raise ValueError("Repeated film")
            except ValueError:
                name = re.search(r'<div class="font-medium">(.*?)</div>', card, re.S)
                title = clean(name[1]) if name and card.count('<div class="font-medium">') == 1 else ""
                skipped.append((f"{group} card {pos}", title if title and "\ufffd" not in title else None))
                continue
            seen.add(row["url"])
            rows.append(row)
    if not rows and (skipped or len(empty) != len(GROUPS) or re.search(
            r"/videos/|aria-roledescription|unavailable|unable to load|maintenance|failed to load|access denied", main, re.I)):
        raise ValueError("No verifiable film listings")
    return rows, skipped, empty


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--title", help="film title fragment")
    parser.add_argument("--genre", help="exact genre label from the list")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        for arg in (args.title, args.genre):
            if arg is not None and not any(c.isalnum() for c in fold(arg)):
                raise InputError("Supply a title fragment or genre containing letters or digits")
        page = fetch_page()
        rows, skipped, empty = parse(page)
        matches = [r for r in rows if (not args.title or fold(args.title) in fold(r["title"]))
                   and (not args.genre or fold(args.genre) in [fold(g) for g in r["genres"]])]
        unknown = [{"title": r["title"], "fields": [key for key, value in r.items() if value is None]}
                   for r in matches if None in r.values()]
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        meta.update(total=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                    data_date=None, currency=None, region=REGION, note=NOTE, unknown=unknown,
                    skipped_count=len(skipped), skipped=[pos for pos, _ in skipped],
                    skipped_titles=[name for _, name in skipped], partial=bool(skipped or unknown or empty))
        if empty and rows:
            meta["note"] += " No verifiable cards in " + ", ".join(empty) + ". Availability unknown."
        if not rows:
            meta["note"] += " No films listed. Availability unknown."
        elif not matches:
            warning = " " + skipped_notice(meta) if skipped else ""
            if empty:
                warning += " Unverified groups: " + ", ".join(empty)
            return error_envelope(6 if skipped or empty else 2, "No verified title and genre match." + warning, meta)
        return result_envelope(matches, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(SOURCE_URL, PUBLISHER, licence=LICENCE), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify NZOS+ catalogue: {exc}"
    return error_envelope(code, message, provenance(SOURCE_URL, PUBLISHER, licence=LICENCE))


def skipped_notice(meta):
    labels = [f"{pos} ({title or 'title unknown'})"
              for pos, title in zip(meta["skipped"], meta["skipped_titles"])]
    return f"Partial. Skipped {meta['skipped_count']} " + ", ".join(labels)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{publisher} | retrieved {retrieved_at}\n{source_url}\n{note}".format(**meta))
        print("{returned} of {total} films".format(**meta))
        if meta["skipped_count"]:
            print(skipped_notice(meta).rstrip())
        for row in data["results"]:
            print(row["title"], row["year"] or "year unknown", row["runtime"] or "runtime unknown",
                  ", ".join(row["genres"]), row["price_display"] or "price unknown", row["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
