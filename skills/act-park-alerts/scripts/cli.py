#!/usr/bin/env python3
"""Read notices posted by Parks ACT and filter by place or notice text."""
import html
import unicodedata
import argparse
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

URL = "https://www.parks.act.gov.au/before-you-go/alerts"
OWNER = "Parks ACT"
NOTE = ("Published notices only. Dates may be future, past or open-ended. Keep the full wording. "
        "Current access, safety and update time are unknown. Other agencies publish separate alerts.")
CREDIT = "© Australian Capital Territory. CC BY 4.0 with exceptions."


def fetch_text(url):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.parks.act.gov.au"}, timeout=15, max_bytes=1500000)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source")
    return raw.decode("utf-8", "replace")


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


def clean(raw):
    text = re.sub(r"<(?:br\b[^>]*|/p|/div)>", " ", raw, flags=re.I)
    text = " ".join(unescape(re.sub(r"<[^>]*>", "", text)).split())
    if not text or "\ufffd" in text:
        raise ValueError("Missing notice text")
    return text


def notice(item, place, url):
    dates = re.match(r'^\s*<span style="font-weight:bold">(.*?)</span>', item, re.S)
    body = item[dates.end():] if dates else item
    links = [urljoin(URL, unescape(href)) for href in re.findall(r'<a\b[^>]*href="([^"]+)"', body)]
    return dict(place=place, place_url=url, date_label=clean(dates[1]) if dates else None,
                text=clean(body), links=[u for u in links if u.startswith(("https://", "http://"))])


def parse(page):
    page = visible_html(page)
    page = re.sub(r"<(script|style|template)\b.*?</\1>|<!--.*?-->", "", page, flags=re.I | re.S)
    if ("</html>" not in page or 'class="alerts"' not in page
            or re.search(r"""pagination|\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next\b|[?&]page=|load more""", page, re.I)):
        raise ValueError("Missing or incomplete alerts page")
    total, = re.findall(r'class="parks-nav__alert-count"[^>]*>\s*(\d+)\s*</div>', page)
    cards = re.findall(r'<article class="alerts__item">(.*?)</article>', page, re.S)
    if not cards or int(total) == 0:
        panels = re.findall(r'<div class="alerts">(.*?)</div>', page, re.S)
        if (cards or int(total) or len(panels) != 1 or panels[0].strip()
                or page.count('class="alerts"') != 1
                or re.search(r'alerts__item|<article|unavailable|unable to load|maintenance', page, re.I)):
            raise ValueError("Unverified empty alerts list")
    if len(cards) != page.count('class="alerts__item"') or len(cards) != page.count('class="alerts__item__right"'):
        raise ValueError("Empty alerts or inconsistent Parks ACT count")
    rows, skipped = [], []
    for index, card in enumerate(cards, 1):
        listing, = re.findall(r'class="alerts__item__right">\s*<ul>(.*?)</ul>\s*</div>', card, re.S)
        items = re.findall(r"<li>(.*?)</li>", listing, re.S)
        if (not items or len(items) != card.count("<li") or len(items) != card.count("</li>")
                or re.sub(r"<li>.*?</li>", "", listing, flags=re.S).strip()):
            raise ValueError("Changed alert structure")
        place = f"place {index}"
        try:
            heading, = re.findall(r'class="alerts__item__left__park">(.*?)</div>', card, re.S)
            place = clean(heading)
            (href, name), = re.findall(r'<a href="([^"]+)">(.*?)</a>', heading, re.S)
            place = clean(name)
            url = unescape(href)
            if (not url.startswith("https://") or not urlsplit(url).hostname
                    or "\ufffd" in url or re.search(r"\s", url)):
                raise ValueError("Unexpected park link")
        except ValueError:
            skipped.extend(f"{place} item {pos}" for pos in range(1, len(items) + 1))
            continue
        for pos, item in enumerate(items, 1):
            try:
                if "\ufffd" in item:
                    raise ValueError("Damaged notice")
                rows.append(notice(item, place, url))
            except ValueError:
                skipped.append(f"{place} item {pos}")
    return rows, len(cards), int(total), skipped


def lookup(args):
    if args.place is not None and not plain(args.place):
        raise Invalid("Supply a place or notice keyword")
    page = fetch_text(URL)
    rows, count, badge, skipped = parse(page)
    listed = len(rows) + len(skipped)
    warning = "" if listed else " No notices listed. Current access unknown."
    if badge not in (count, listed):
        warning = (f" Warning: the navigation badge shows {badge}, but the page lists "
                   f"{listed} notices for {count} places. Some notices may be missing.")
    if skipped:
        warning += f" Skipped {len(skipped)} unreadable notices: {', '.join(skipped)}. Coverage partial."
    term = plain(args.place) if args.place else ""
    matches = [r for r in rows if any(term in plain(r[key]) for key in ("place", "date_label", "text"))]
    if not matches and listed and warning:
        raise ValueError("No verified match." + warning)
    if not matches and listed:
        raise Invalid("No matching published notice. Current access unknown.")
    meta = provenance(URL, OWNER, licence=CREDIT)
    meta.update(place_cards=count, listed=listed, skipped=len(skipped), returned=len(matches), total_matches=len(matches),
                paging_complete=True, partial_coverage=True, notice=NOTE + warning, timezone="Australia/Sydney", updated_at=None)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--place", help="substring of place heading, date label or notice text")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except Invalid as exc:
        data = error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        data = error_envelope(code, f"Source unavailable. {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        data = error_envelope(6, f"Unusable Parks ACT alerts. {exc}", provenance(URL, OWNER))
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"], CREDIT)
        print(f"{meta['returned']} of {meta['listed']} notices. ACT local time.", meta["notice"])
        for row in data["results"]:
            print(row["place"], row["date_label"] or "No separate date label", row["place_url"], sep=" | ")
            print(row["text"])
            for link in row["links"]:
                print(link)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
