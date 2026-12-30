#!/usr/bin/env python3
"""Read Fremantle Markets trading hours and trader stall locations."""
import unicodedata
import argparse
from datetime import date, datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Fremantle Markets"
ROOT = "https://fremantlemarkets.com.au/"
URLS = {"traders": ROOT + "meet-our-traders", "hours": ROOT + "trading-days-%26-hours"}
SITEMAP = ROOT + "sitemap.website.xml"
AREAS = {"hall": "Hall", "yard": "Yard", "lane": "Market Lane"}
AWST = timezone(timedelta(hours=8), "AWST")
STALL = r"(?:[A-Za-z]?\d{1,3}(?:[A-Za-z]|[-\u2010-\u2015\u2212]\d)?|[A-Za-z])"
NOTES = {"traders": "Directory only. Individual attendance and stock unknown. Stalls can be shared.",
         "hours": "Published notices only. Missing dates and individual trader hours are unconfirmed."}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def area_key(value):
    key = plain(value)
    return "lane" if key == "market lane" else key


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    shop = sub.add_parser("traders", help="Find traders and stalls", allow_abbrev=False)
    shop.add_argument("--name", help="part of a trader name")
    shop.add_argument("--area", type=area_key, choices=AREAS)
    shop.add_argument("--stall", type=plain, help="exact stall code, including a member of a shared listing")
    shop.add_argument("--page", type=int, default=1, help="1-based page of 25 entries")
    shop.add_argument("--json", action="store_true")
    hours = sub.add_parser("hours", help="Regular and holiday trading notices", allow_abbrev=False)
    hours.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "traders" and (args.page < 1 or (args.name is not None and not plain(args.name))):
        raise InvalidInput("Use a positive page number and nonblank name")
    if args.command == "traders" and args.stall is not None and not re.fullmatch(STALL, args.stall.replace(" ", "-")):
        raise InvalidInput("Enter a single stall code such as Y2 or 9-1")
    return args


def get(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"fremantlemarkets.com.au"}, timeout=15, max_bytes=1_500_000,
                                        expect_json=False)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or unquote(actual.path).removesuffix("/") != unquote(expected.path) or actual.query):
        raise ValueError("Redirect changed the requested source")
    return raw.decode("utf-8", "replace")


def text(value):
    if re.search(r"\ufffd|<(?:s|strike|del|template)\b"
                 r"""|<[^>]*(?:\shidden\b|aria-hidden\s*=\s*['"]?true|display\s*:\s*none|line-through|visibility\s*:\s*hidden)""",
                 value, re.I):
        raise ValueError("Hidden or withdrawn market information")
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def modified(url, today):
    tree = ET.fromstring(get(SITEMAP))
    stamp, = [e.findtext("{*}lastmod") for e in tree.findall("{*}url") if e.findtext("{*}loc") == url]
    updated = date.fromisoformat(stamp)
    if updated > today:
        raise ValueError("Future sitemap date")
    return updated


def traders(page):
    # Join the three fields by menu item ID. The site's PRICE slot holds the area.
    page = re.sub(r"<!--.*?-->|<script\b[^>]*>.*?</script>", "", page, flags=re.I | re.S)
    if re.search(r"""rel=['"]next|unable to load""", page, re.I):
        raise ValueError("Paged or unavailable trader listings")
    fields, repeated = {}, set()
    unavailable = {m.start() for m in re.finditer("unavailable", page, re.I)}
    markers = 0
    for kind, tag in (("TITLE", "h4"), ("PRICE", "div"), ("DESC", "div")):
        # A missing closing tag must never consume the next field, especially
        # a description containing contact details after an unfinished title.
        pattern = (rf'<{tag}\b[^>]*\sdata-aid="MENU_SECTION(\d+)_ITEM(\d+)_{kind}"[^>]*>'
                   rf'(?:(?!<(?:h4|div)\b).)*?</{tag}>')
        for match in re.finditer(pattern, page, re.S):
            key = tuple(map(int, match.groups()))
            entry = fields.setdefault(key, {})
            if kind in entry:
                repeated.add(key)
            entry[kind] = match[0]
            if unavailable:
                unavailable = {pos for pos in unavailable if not match.start() <= pos < match.end()}
            if kind == "DESC":
                markers += match[0].count("Stall Number")
    # Allow an unrecognised description only when we can count a missing
    # description against a known item. Extra unaccounted listings are fatal.
    missing = sum("DESC" not in entry for entry in fields.values())
    if (not fields or unavailable or page.count("Stall Number") > markers + missing
            or 'data-aid="MENU_SECTION_FOOTNOTE_RENDERED"' not in page):
        raise ValueError("Incomplete trader listings")
    rows, skipped = [], []
    indexes = {}
    for (section, item), entry in sorted(fields.items()):
        if section > len(indexes) or item != indexes.get(section, 0):
            raise ValueError("Missing trader entry")
        indexes[section] = item + 1
        label = f"Section {section}, item {item}"
        try:
            name = text(entry.get("TITLE", ""))
            if name:
                label += f" ({name})"
            area = text(entry.get("PRICE", ""))
            if (section, item) in repeated or not name or plain(name) == "unavailable" or area not in AREAS.values():
                raise ValueError("Missing or repeated field or unknown area")
            # Only the stall paragraph is public output. Never echo the description on failure.
            description = entry.get("DESC", "")
            if re.search(r"\bunavailable\b", text(description), re.I):
                raise ValueError("Unavailable listing")
            parts = re.split(r"</p>|<br\s*/?>", description)
            stalls = [text(p) for p in parts if "Stall Number" in p]
            if len(stalls) != 1:
                raise ValueError("Missing or repeated stall")
            match = re.fullmatch(rf"Stall Number\s*:\s*({STALL}(?:(?:, | & ){STALL})*|Market Lane Saturday & Sunday)",
                                 stalls[0])
            if not match:
                raise ValueError("Unexpected stall label")
            rows.append(dict(name=name, area=area, stall=match[1]))
        except ValueError as exc:
            skipped.append(f"{label}: {exc}")
    if not rows:
        raise ValueError("No verified traders")
    return rows, skipped


def hours(page):
    if re.search(r"""rel=['"]next""", page, re.I):
        raise ValueError("Paged trading notices")
    fields = re.findall(r'(<h4\b[^>]*\sdata-aid="CONTENT_HEADLINE(\d+)_RENDERED"[^>]*>.*?</h4>)(.*?)</div>', page, re.S)
    if not fields or len(fields) != page.count('data-aid="CONTENT_DESCRIPTION'):
        raise ValueError("Incomplete hours sections")
    rows, years, skipped = [], set(), []
    seen = set()
    for title, index, body in fields:
        heading = text(title)
        if f'data-aid="CONTENT_DESCRIPTION{index}_RENDERED"' not in body:
            raise ValueError("Mismatched trading notice")
        try:
            lines = [text(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S) if text(p)]
            if not lines or " ".join(lines) != text(body):
                raise ValueError("Incomplete trading notice")
        except ValueError:
            lines = []
        if not rows:
            if (heading != "Opening Hours" or not lines or not lines[0].startswith("Friday")
                    or not any(v.startswith("Yard ") for v in lines) or not any(v.startswith("Hall ") for v in lines)):
                raise ValueError("Missing regular trading hours")
        else:
            match = re.fullmatch(r"(\d{4}) Public Holidays & Extra Trading Days", heading)
            if not match or int(match[1]) in seen:
                raise ValueError("Unrecognised or repeated holiday heading")
            seen.add(int(match[1]))
            if not any(re.search(r"\b(?:OPEN|CLOSED)\b", v) for v in lines):
                skipped.append(f"{heading}: unreadable holiday notices")
                continue
            years.add(int(match[1]))
        rows.append(dict(heading=heading, notices=lines))
    if not years:
        raise ValueError("Missing holiday coverage")
    return rows, years, skipped


def run(argv):
    meta = provenance(ROOT, OWNER, licence="Copyright Fremantle Markets. All rights reserved.")
    try:
        args = arguments(argv)
        url = URLS[args.command]
        meta["source_url"] = url
        today = datetime.now(AWST).date()
        updated = modified(url, today)
        source = get(url)
        if "</html>" not in source:
            raise ValueError("Incomplete market page")
        if args.command == "hours":
            rows, years, skipped = hours(source)
            number = 1
        else:
            rows, skipped = traders(source)
            meta["directory_total"] = len(rows) + len(skipped)
            if args.area:
                rows = [r for r in rows if r["area"] == AREAS[args.area]]
            if args.name:
                rows = [r for r in rows if plain(args.name) in plain(r["name"])]
            if args.stall:
                rows = [r for r in rows if args.stall in
                        [plain(code) for code in re.split(r", | & ", r["stall"])]]
            number = args.page
        start = (number - 1) * 25
        page = rows[start:start + 25] if args.command == "traders" else rows
        more = start + len(page) < len(rows)
        note = NOTES[args.command]
        if args.command == "hours" and max(years) < today.year:
            note += " Verified holiday dates have passed. Current holiday hours unknown."
        if (today - updated).days > 90:
            note = "Sitemap date over 90 days old. " + note
        meta.update(latest_data=updated.isoformat(), sitemap_url=SITEMAP, timezone="AWST (UTC+8)",
                    matches=len(rows), page=number, returned=len(page), next_page=number + 1 if more else None,
                    paging_finished=not more, note=note, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)
        if not page:
            if skipped:
                raise ValueError("Incomplete directory, cannot verify this selection. " + " | ".join(skipped))
            raise InvalidInput("No matching traders on this page")
        return result_envelope(page, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except (ValueError, KeyError, TypeError, ET.ParseError) as exc:
        return error_envelope(6, f"Could not verify market listing: {exc}", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, meta["source_url"], "| retrieved", meta["retrieved_at"], "| sitemap", meta["latest_data"])
        print(meta["timezone"], meta["note"])
        if meta["partial"]:
            print(f'Partial results. {meta["skipped_count"]} skipped.', *meta["skipped"], sep="\n")
        print(f'{meta["returned"]} of {meta["matches"]} matches. Next page {meta["next_page"] or "none"}.')
        for row in data["results"]:
            if "notices" in row:
                print(row["heading"], *row["notices"], sep="\n")
            else:
                print(row["name"], row["area"], row["stall"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
