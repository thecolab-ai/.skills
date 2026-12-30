#!/usr/bin/env python3
"""Read NZ Opera listings or performance dates from a listed production."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

URL = "https://nzopera.com/whats-on/"
OWNER = "New Zealand Opera"
DATE_LABEL = r"(?:(\w+) )?(\d{1,2}(?: & \d{1,2})*) ([A-Za-z]+)(?: (\d{4}))?"
CLOCK = r"(?:0?[1-9]|1[0-2])(?:[:.][0-5][0-9])?"
TIME_LABEL = rf"(?:{CLOCK} *(?:am|pm)? *[–-] *)?{CLOCK} *(?:am|pm)"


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


def clean(raw):
    raw = re.sub("<br */?>", " ", raw)
    label = " ".join(html.unescape(re.sub("<[^>]+>", "", raw)).split())
    if not label:
        raise ValueError("Empty schedule label")
    return label


def read(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"nzopera.com"}, max_bytes=2000000, timeout=14)
    page = raw.decode("utf-8")
    if (final.removesuffix("/") != url.removesuffix("/") or "</html>" not in page
            or re.search(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])""", page, re.I)
            or "page-numbers" in page or "gb-query-loop-load-more" in page):
        raise ValueError("Incomplete, redirected or paginated listing")
    return page


def day(value):
    return datetime.strptime(value, "%d %B %Y").date().isoformat()


def catalogue(page, today, skipped):
    page = re.sub(r"<!--.*?-->|<script\b.*?</script>", "", page, flags=re.I | re.S)
    if (page.count("gb-query-loop-wrapper") == 1 and "gb-query-loop-item" not in page
            and "home_opera_title" not in page and "gb-headline-card-date" not in page
            and not re.search("unavailable|unable to load|maintenance|temporarily offline|server error",
                              re.sub("<[^>]+>", " ", page), re.I)
            and re.search(r'<div class="gb-grid-wrapper [^"]*gb-query-loop-wrapper">\s*</div>', page)):
        return {}
    cards = re.split(r'<div class="[^"]*\bgb-query-loop-item\b[^"]*">', page)[1:]
    rows = {}
    seen = set()
    if len(re.findall(r'<h2 [^>]*home_opera_title', page)) > len(cards):
        raise ValueError("Missing index cards")
    for number, card in enumerate(cards, 1):
        titles = re.findall(
            r'<h2 class="[^"]*home_opera_title">\s*<a href="(https://nzopera\.com/opera/([a-z0-9-]+)/)">(.*?)</a>',
            card, re.S)
        for _, slug, _ in titles:
            if slug in seen:
                raise ValueError("Duplicate production")
            seen.add(slug)
        try:
            (url, slug, name), = titles
            raw, = re.findall(r'<p class="[^"]*gb-headline-card-date">(.*?)</p>', card, re.S)
            label = clean(raw)
            first, _, last = label.replace(",", "").rpartition(" – ")
            end = day(last)
            start = day(first + " " + end[:4]) if first else end
            if end < start:
                raise ValueError("Reversed dates")
            title = clean(name)
        except ValueError:
            link = re.search(r'/opera/([a-z0-9-]+)/', card)
            skipped.append(link[1] if link else f"production {number}")
            continue
        rows[slug] = dict(title=title, slug=slug, url=url, advertised_dates=label,
                          advertised_start=start, advertised_end=end, past_advertised_end=end < today)
    if not rows:
        raise ValueError("Missing or incomplete index")
    return rows


def dates(label, year, city, skipped):
    match = re.fullmatch(DATE_LABEL, label)
    if not match:
        raise ValueError("Unrecognised performance date")
    weekday, numbers, month, stated = match.groups()
    if not stated and not weekday:
        raise ValueError("Missing year and weekday")
    for number in numbers.split(" & "):
        stamp = f"{number} {month} {stated or year}"
        try:
            value = day(stamp)
        except ValueError:
            skipped.append(f"{city} {stamp}")
            continue
        if weekday and datetime.fromisoformat(value).strftime("%A") != weekday:
            skipped.append(f"{city} {weekday} {stamp} (weekday mismatch)")
            continue
        yield value, stated is None


def production_details(page):
    details = {"duration": None, "language": None}
    for heading, raw in re.findall(
            r'<h\d class="[^"]*opera_sidebar_subhead[^"]*">\s*(DURATION|LANGUAGE)\s*</h\d>\s*'
            r'<p class="[^"]*opera_sidebar_details__small">(.*?)</p>', page, re.S | re.I):
        key = heading.lower()
        # A second DURATION heading on Toiere introduces acknowledgements.
        if details[key] is None:
            try:
                value = clean(raw)
            except ValueError:
                continue
            if key != "duration" or re.search(r"\d+\s*(?:hours?|minutes?|mins?)\b", value, re.I):
                details[key] = value
    return details


def schedule(page, show, today, skipped):
    title, = re.findall(r'<h1 class="[^"]*opera_h1">(.*?)</h1>', page, re.S)
    if clean(title) != show["title"]:
        raise ValueError("Production title mismatch")
    sidebar, = re.findall(r'<div class="[^"]*opera_sidebar_container">(.*?)<h\d class="[^"]*opera_sidebar_subhead',
                          page, re.S)
    groups = re.split(r'<div class="[^"]*opera_sidebar_divider">', sidebar)
    if "<p " in groups[-1]:
        raise ValueError("Unclosed schedule group")
    rows = []
    shared_city = None
    for number, block in enumerate(groups[:-1], 1):
        parts = re.findall(r'<p class="[^"]*opera_sidebar_(city|title|details)\b[^"]*">(.*?)</p>', block, re.S)
        city = None
        try:
            paragraphs = len(parts)
            # Outdoor concerts label their shared city as a title above the first date.
            if parts and parts[0][0] == "city":
                shared_city = None
                city = clean(parts.pop(0)[1])
            elif number == 1 and len(parts) > 1 and parts[1][0] == "title" and clean(parts[0][1]).isupper():
                shared_city = city = clean(parts.pop(0)[1])
            elif shared_city:
                city = shared_city
            else:
                raise ValueError("Missing city")
            if paragraphs != block.count("<p "):
                raise ValueError("Changed schedule block")
            pairs = []
            while len(parts) >= 3 and parts[0][0] == "title" and parts[1][0] == "details":
                pairs.append((parts.pop(0)[1], parts.pop(0)[1]))
            if not pairs or [k for k, _ in parts] not in (["title"], ["title", "details"]):
                raise ValueError("Missing performance or venue")
            venue = clean(parts[0][1])
            note = clean(parts[1][1]) if len(parts) == 2 else None
            if (re.fullmatch(DATE_LABEL, venue) or re.fullmatch(TIME_LABEL, venue)
                    or re.fullmatch(TIME_LABEL, note or "")):
                raise ValueError("Performance date or time in place of venue")
        except ValueError:
            skipped.append(f"{city or show['slug']} (venue group {number})")
            continue
        for position, (raw_date, raw_time) in enumerate(pairs, 1):
            label = f"date group {position}"
            try:
                label = clean(raw_date)
                time = clean(raw_time)
                if not re.fullmatch(TIME_LABEL, time):
                    raise ValueError("Unrecognised performance time")
                slots = list(dates(label, show["advertised_end"][:4], city, skipped))
            except ValueError:
                skipped.append(f"{city} {label}")
                continue
            for date, index_year in slots:
                outside = not show["advertised_start"] <= date <= show["advertised_end"]
                rows.append(dict(city=city, venue=venue, venue_note=note,
                                 date=date, date_label=label, year_from_index=index_year, time_label=time,
                                 past_date=date < today, outside_advertised_dates=outside))
    if not rows or len({(r["venue"], r["date"], r["time_label"]) for r in rows}) != len(rows):
        raise ValueError("Missing or repeated performance")
    return sorted(rows, key=lambda row: row["date"])


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    commands.add_parser("list").add_argument("--json", action="store_true")
    detail = commands.add_parser("show")
    detail.add_argument("slug", help="Production slug or unique full title")
    detail.add_argument("--json", action="store_true")
    url = URL
    retry = None
    try:
        args = parser.parse_args(argv)
        today = nztime.now().date().isoformat()
        skipped = []
        index = catalogue(read(url), today, skipped)
        warning = "Update date unknown. Includes past listings. Confirm any changes on the production page."
        info = {}
        if not index:
            results = []
            warning += " No productions listed. Performance dates unknown."
        elif args.command == "list":
            results = list(index.values())
            warning += " Advertised ranges can omit performances. Check show for dates outside these ranges."
        else:
            show = index.get(args.slug)
            if not show:
                term = plain(args.slug)
                candidates = [r for r in index.values() if term and term in (plain(r["title"]), plain(r["slug"]))]
                if skipped:
                    raise ValueError("Incomplete index. Use a listed slug. Skipped: " + ", ".join(skipped))
                if not candidates:
                    raise Invalid("No matching slug or title in What’s On. Use list for exact slugs.")
                if len(candidates) > 1:
                    raise Invalid("Multiple productions. Use a slug: " + ", ".join(r["slug"] for r in candidates))
                show, = candidates
            url = show["url"]
            page = read(url)
            results = schedule(page, show, today, skipped)
            show.update(production_details(page))
            info = dict(index_url=URL, production=show)
            if any(row["outside_advertised_dates"] for row in results):
                warning += " Conflict: the production lists dates outside the advertised range."
        if skipped:
            warning += f" Skipped {len(skipped)} unreadable entries: {', '.join(skipped)}."
        meta = provenance(url, OWNER, licence="Copyright NZ Opera")
        meta.update(**info, total=len(results), returned=len(results), paging_complete=True,
                    as_of_nz=today, timezone="Pacific/Auckland", warning=warning)
        return result_envelope(results, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        code, message = 6, f"Cannot verify NZ Opera schedule: {exc}"
    return error_envelope(code, message, provenance(url, OWNER), retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("{total} listings | NZ dates as of {as_of_nz} | {warning}".format(**meta))
        if "production" in meta:
            show = meta["production"]
            print(show["title"], "advertised", show["advertised_dates"], meta["index_url"])
            for key in ("duration", "language"):
                if show[key]:
                    print(key.title(), show[key])
        for row in data["results"]:
            if "slug" in row:
                print(row["slug"], row["title"], row["advertised_dates"], row["url"],
                      "past advertised end" if row["past_advertised_end"] else "")
            else:
                print(row["date"], row["time_label"], row["city"], row["venue"], row["venue_note"] or "",
                      "year from index" if row["year_from_index"] else "", "past" if row["past_date"] else "",
                      "outside advertised dates" if row["outside_advertised_dates"] else "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
