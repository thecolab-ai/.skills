#!/usr/bin/env python3
"""Look up Theatre North programme dates and advertised price categories."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit
from datetime import date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "theatrenorth.com.au"
URL = "https://" + HOST + "/whats-on"
OWNER = "Theatre North"
ROOT = "https://" + HOST + "/"
ZONE = "Australia/Hobart"
WARNING = ("Programme dates only. No revision date given. Times, changes, availability and final prices "
           "unknown. Listed prices in Australian dollars assumed. Fees may apply.")
# HTML rel is a space-separated list of link types.
PAGING = re.compile(
    r"""(?<![\w-])rel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])"""
    r"""|\bhref\s*=\s*["']?[^"'<>\s]*(?:[?&](?:amp;)?page=|/page/)\d|page-numbers|load more""", re.I
)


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


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)
    target = urlsplit(final)
    source = urlsplit(url)
    if (target.scheme != source.scheme or target.hostname != source.hostname or target.query
            or target.path.removesuffix("/") != source.path.removesuffix("/")):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def fetch(url):
    page = fetch_text(url)
    if ("</html>" not in page or "\ufffd" in page or
            PAGING.search(page)):
        raise ValueError("Incomplete or paged source")
    return page


def event(attrs, card, today):
    dates, = re.findall(r'data-dates="([^"]*)"', attrs)
    href, = re.findall(r'<a href="([^"]+)">', card)
    slug = href.removeprefix(ROOT)
    title, = re.findall(r"<h3>(.*?)</h3>", card, re.S)
    (venue, label), = re.findall(r'<span class="venue">(.*?)</span>\s*<span>(.*?)</span>', card, re.S)
    if not (card.count("eventList h-100") == 1 and href.startswith(ROOT)
            and re.fullmatch(r"[a-z0-9-]+", slug) and clean(title) and clean(venue)):
        raise ValueError("Invalid event identity")
    days = [date.fromisoformat(x) for x in dates.split(",")]
    shown = days[0].strftime("%d %b")
    if days[-1] != days[0]:
        shown += days[-1].strftime(" - %d %b")
    if days != sorted(days) or clean(label) != shown:
        raise ValueError("Event dates disagree with programme label")
    categories = [clean(item) for value in re.findall(r'data-category="([^"]*)"', attrs)
                  for item in value.split(",") if clean(item)]
    return dict(show=slug, title=clean(title), venue=clean(venue), url=href, categories=categories,
                dates=list(dict.fromkeys(x.isoformat() for x in days)), last_date_passed=days[-1] < today)


def programme(page, today):
    page = re.sub(r"<!--.*?-->|<script\b.*?</script>", "", page, flags=re.I | re.S)
    cards = [(attrs, card) for attrs, card in re.findall(r"<li\b([^>]*)>(.*?)</li>", page, re.S)
             if 'data-dates=' in attrs or "eventList h-100" in card]
    if (not cards or sum(a.count('data-dates=') for a, _ in cards) != page.count('data-dates=')
            or sum(c.count("eventList h-100") for _, c in cards) != page.count("eventList h-100")):
        raise ValueError("Incomplete programme")
    # A card with broken dates or venue can still duplicate a verified URL.
    counts = Counter(href for _, card in cards for href in re.findall(r'<a href="([^"]+)">', card))
    rows, skipped = [], []
    for i, (attrs, card) in enumerate(cards, 1):
        try:
            rows.append(event(attrs, card, today))
        except ValueError:
            title = re.search(r"<h3>(.*?)</h3>", card, re.S)
            skipped.append((title and clean(title[1])) or f"Event {i}")
    skipped.extend(r["title"] for r in rows if counts[r["url"]] > 1)
    rows = [r for r in rows if counts[r["url"]] == 1]
    if not rows or all(r["last_date_passed"] for r in rows):
        raise ValueError("No verifiable current programme")
    return rows, skipped


def price_lines(table, skipped, heading):
    lines = re.findall(r"<li>(.*?)</li>", table, re.S)
    if table.count("<li") != len(lines):
        raise ValueError("Incomplete price list")
    verified = []
    for i, raw in enumerate(lines, 1):
        line = clean(raw)
        if line == "-":
            continue
        if (re.search(r"<(?:s|strike|del)\b|line-through", raw, re.I)
                or "$" not in line or re.search(r"\$(?!\s*\d+(?:\.\d{2})?(?!\d|\.\d))", line)):
            label = line.partition("$")[0].strip(" -") or f"line {i}"
            skipped.append(f"{heading}: {label}")
        else:
            verified.append(line)
    if not verified:
        raise ValueError("Cannot verify pricing table")
    return verified


def panel_text(page, heading):
    title = re.search(heading + r"\s*</h4>", page)
    if not title:
        return None
    # Keep consecutive paragraphs, including the site's nested paragraph wrappers.
    paragraph = re.compile(r"\s*<p\b[^>]*>.*?</p>(?:\s*</p>)*", re.S)
    end = title.end()
    while match := paragraph.match(page, end):
        end = match.end()
    return clean(page[title.end():end]) or None


def prices(page, row):
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    titles = {clean(v) for v in re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)}
    if canonical != row["url"] or titles != {row["title"]}:
        raise ValueError("Unexpected show page")
    table, = re.findall(r'<ul class="pricingTable list-unstyled">(.*?)</ul>', page, re.S)
    skipped = []
    lines = price_lines(table, skipped, "Summary")
    panel = page.partition('id="scrollspy_pricing"')[2].split('<div class="tab-pane', 1)[0]
    block_tag = r'<div class="(?:pricingBlock|castBlock)">'
    blocks = re.findall(block_tag + r'\s*<h3>(.*?)</h3>\s*'
                        r'<ul class="list-unstyled">(.*?)</ul>', panel, re.S)
    priced_lists = [ul for ul in re.findall(r"<ul\b[^>]*>(.*?)</ul>", page, re.S) if "$" in ul]
    if (len(blocks) != len(re.findall(block_tag, panel)) or len(priced_lists) != len(blocks) + 1
            or ('id="scrollspy_pricing"' in page and not blocks)):
        raise ValueError("Unrecognised additional pricing information")
    additional = [{"heading": clean(h) or None, "prices": price_lines(ul, skipped, clean(h) or "Details")}
                  for h, ul in blocks]
    notes = []
    early_bird = []
    for paragraph in re.findall(r"<p\b[^>]*>(.*?)</p>", page, re.S):
        # Notes use double breaks between topics and single breaks after headings.
        for section in re.split(r"(?:<br\s*/?>\s*){2,}", paragraph, flags=re.I):
            notice = clean(section)
            if re.search(r"\bearly[\s-]*bird\b", notice, re.I) and notice not in early_bird:
                early_bird.append(notice)
        text = clean(paragraph)
        if re.search(r"\b(?:fees?|surcharge)\b", text, re.I):
            notes.append(text.split("Processing Fee Info:")[-1].strip())
    warning = ("Summary and detailed prices may disagree. Range limits are unverified. "
               "Report both lists.") if additional else None
    if skipped:
        warning = "Price list incomplete. " + (warning or "Some categories could not be verified.")
    # Use the visible event panel, never inferred times from ticketing metadata.
    return dict(running_time=panel_text(page, "Running Time"),
                show_notes=panel_text(page, "Notes"),
                skipped_prices=skipped, skipped_price_count=len(skipped),
                listed_prices=lines, fee_notices=notes or None, additional_price_lists=additional,
                early_bird_notices=early_bird or None, price_warning=warning)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--date", type=date.fromisoformat)
    parser.add_argument("--show", help="programme ID or unique full title for prices")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        term = plain(args.show)
        if args.show is not None and not term:
            raise Invalid("Supply a show ID or title")
        rows, skipped = programme(fetch(URL), datetime.now(ZoneInfo(ZONE)).date())
        selected = [r for r in rows if not args.date or args.date.isoformat() in r["dates"]]
        if args.show:
            # An explicit ID takes priority over a title that looks like it.
            if any(r["show"] == args.show for r in rows):
                selected = [r for r in selected if r["show"] == args.show]
            else:
                if term in map(plain, skipped):
                    raise ValueError("Cannot verify a unique title on partial programme. Skipped " + ", ".join(skipped))
                selected = [r for r in selected if term in (plain(r["show"]), plain(r["title"]))]
        if not selected:
            if skipped:
                raise ValueError("Inconclusive filter on partial programme. Skipped " + ", ".join(skipped))
            raise Invalid("No matching date or show. List the current programme for show IDs.")
        if args.show:
            if len(selected) != 1:
                raise Invalid("Ambiguous show title. Use a programme ID.")
            row, = selected
            url = row["url"]
            row.update(prices(fetch(url), row))
        meta = provenance(url, OWNER, licence="© Theatre North Inc. No open licence identified.")
        meta.update(timezone=ZONE, latest_data=max((r["dates"][-1] for r in rows), default=None),
                    latest_data_kind="last programme date", programme_url=URL,
                    warning=WARNING,
                    partial=bool(skipped or selected[0].get("skipped_prices")),
                    skipped=skipped, skipped_count=len(skipped),
                    listed=len(rows) + len(skipped), returned=len(selected), paging_complete=True)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        return error_envelope(6, f"Cannot verify source data: {exc}", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["listed"], ZONE, m["warning"])
        if m["skipped"]:
            print("Skipped", m["skipped_count"], ", ".join(m["skipped"]))
        for r in data["results"]:
            print(r["show"], r["title"], r["venue"], ", ".join(r["dates"]), r["url"], sep=" | ")
            if r["categories"]:
                print(", ".join(r["categories"]))
            if r["last_date_passed"]:
                print("All dates past")
            if "listed_prices" in r:
                if r["running_time"]:
                    print("Running time", r["running_time"])
                if r["show_notes"]:
                    print(r["show_notes"])
                print("Pricing summary")
                print(*r["listed_prices"], sep="\n")
                for notice in r["early_bird_notices"] or []:
                    print(notice)
                if r["price_warning"]:
                    print(r["price_warning"])
                if r["skipped_prices"]:
                    print("Skipped prices", r["skipped_price_count"], ", ".join(r["skipped_prices"]))
                for block in r["additional_price_lists"]:
                    print("Detailed prices", block["heading"] or "")
                    print(*block["prices"], sep="\n")
                print(*(r["fee_notices"] or ["Fees unknown"]), sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
