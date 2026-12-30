#!/usr/bin/env python3
"""Read The Court Theatre access dates and confirm times by show."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

from nztime import NZ

OWNER = "The Court Theatre"
URL = "https://courttheatre.org.nz/whats-on/access/"
LABELS = {"nzsl": "NZSL", "relaxed": "Relaxed", "audio": "Audio Described",
          "communication": "Communication Friendly"}
WARNING = ("Page update time unknown. Published dates may have passed or changed. "
           "Confirm with the theatre. Ticket availability unknown.")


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


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def read(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"courttheatre.org.nz"}, timeout=14, max_bytes=1500000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query != expected.query):
        raise ValueError("Redirect changed the requested page or filters")
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", raw.decode("utf-8"), flags=re.I | re.S)
    if "</html>" not in page or re.search(r"service unavailable|unable to load shows|down for maintenance", page, re.I):
        raise ValueError("Unexpected redirect or incomplete page")
    return page


def schedule(page):
    if re.search(r"""\brel\s*=\s*['"]?next\b|class=['"]pagination|load-more""", page, re.I):
        raise ValueError("Unexpected paging on access calendar")
    if "<title>Access » The Court Theatre</title>" not in page or "Learn More About Accessibility" not in page:
        raise ValueError("Cannot verify access page")
    parts = re.split(r'<h2 class="date-heading mb-4">([^<]*)</h2>', page)
    rows, skipped = [], []
    for label, section in zip(parts[1::2], parts[2::2]):
        cards = section.split('<div class="show-item mb-4">')[1:]
        if not cards:
            raise ValueError("Date with missing performances")
        for card in cards:
            title = re.search(r'<h3 class="show-title">(.*?)</h3>', card, re.S)
            name = clean(title[1]) if title else ""
            try:
                day = datetime.strptime(label, "%d %B %Y").date()
                if not title or re.search(r"<(?:del|s|strike)\b|line-through", title[1], re.I):
                    raise ValueError("Missing or withdrawn production")
                url, = re.findall(r'^\s*<a href="([^"]+)">(?:(?!</a>).)*</a>\s*$', title[1], re.S)
                access, = re.findall(r'<div class="show-accessibility">([^<]+)</div>', card)
                if not re.fullmatch(r"https://courttheatre\.org\.nz/shows/[a-z0-9-]+/", url):
                    raise ValueError("Unexpected production URL")
                if not name or "�" in name or clean(access) not in LABELS.values():
                    raise ValueError("Unknown production or access type")
            except ValueError:
                pos = len(rows) + len(skipped) + 1
                skipped.append(f"{label} listing {pos}" + (f" ({name})" if name else ""))
                continue
            rows.append(dict(title=name, access=clean(access), date=day.isoformat(),
                             slug=url.split("/")[-2], url=url, starts_at=None, touch_tour_at=None))
    if not rows:
        raise ValueError("Missing or unreadable access calendar")
    total = len(rows) + len(skipped)
    if (total != page.count('class="show-item') or page.count('class="show-title"') > total
            or page.count('class="show-accessibility"') > total
            or len(rows) != len({(r["url"], r["date"], r["access"]) for r in rows})
            or len(parts)//2 != page.count('class="date-heading')):
        raise ValueError("Incomplete or repeated performances")
    return rows, skipped


def select_show(rows, show):
    term = plain(show)
    exact = [r for r in rows if r["slug"] == show]
    matches = exact or [r for r in rows if plain(r["title"]) == term]
    if not matches:
        matches = [r for r in rows if term in plain(r["title"]) or term in plain(r["slug"])]
    slugs = sorted({r["slug"] for r in matches})
    if len(slugs) > 1:
        raise Invalid("Multiple productions match. Use a slug from " + ", ".join(slugs))
    # A title identifies the production. Individual dates can have extra title text.
    return [r for r in rows if r["slug"] in slugs]


def at(day, clock):
    fmt = "%I:%M%p" if ":" in clock else "%I%p"
    start = datetime.strptime(day + " " + clock, "%Y-%m-%d " + fmt).replace(tzinfo=NZ)
    if start.hour < 4:
        raise ValueError("Unexpected early time")
    return start.isoformat()


def times(page, rows, skipped):
    block, = re.findall(r'Accessible Performances\s*</button>(?:(?!</div>).)*?<div class="credits-text">(.*?)</div>',
                        page, re.S)
    notes = re.findall(r"<p>(.*?)</p>", block, re.S)
    if not notes or re.sub(r"<p>.*?</p>", "", block, flags=re.S).strip():
        raise ValueError("Unrecognised access notes")
    verified = []
    for row in rows:
        kind = "NZSL Interpreted" if row["access"] == "NZSL" else row["access"]
        day = datetime.fromisoformat(row["date"])
        date = f"{day:%A} {day.day} {day:%B %Y}"
        clock = r"(\d{1,2}(?::\d\d)?[ap]m)"
        pattern = (kind + " Performance " + clock + ", " + date
                   + "(?: Includes a pre-show touch tour at " + clock + ")?")
        try:
            (note, matched), = [(n, m) for n in notes if (m := re.fullmatch(pattern, clean(n)))]
            if re.search(r"<(?:del|s|strike)\b|line-through", note, re.I):
                raise ValueError("Withdrawn access information")
            start = at(row["date"], matched[1])
            tour = at(row["date"], matched[2]) if matched[2] else None
            if tour and tour >= start:
                raise ValueError("Conflicting touch tour time")
            verified.append(dict(row, starts_at=start, touch_tour_at=tour))
        except ValueError:
            skipped.append(f"{row['title']} ({row['access']}, {row['date']})")
    if not verified:
        raise ValueError("No verifiable times for " + ", ".join(skipped))
    return verified


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--access", choices=LABELS)
    parser.add_argument("--show", help="Production slug or unique title fragment to verify times")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.show is not None and not plain(args.show):
            raise Invalid("Expected production slug or title")
        rows, skipped = schedule(read(URL))
        total = len(rows) + len(skipped)
        selected = select_show(rows, args.show) if args.show else rows
        matches = [r for r in selected if not args.access or r["access"] == LABELS[args.access]]
        if not matches:
            if skipped:
                raise ValueError("Cannot verify a match. Skipped " + ", ".join(skipped))
            raise Invalid("No matching performances on this access page")
        if args.show:
            matches = times(read(matches[0]["url"]), matches, skipped)
        meta = provenance(URL, OWNER, licence="Copyright The Court Theatre")
        meta.update(total=total, returned=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    latest_data=None, timezone="Pacific/Auckland", warning=WARNING)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify Court Theatre access list: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)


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
        print("{returned} of {total} | {timezone} | {warning}".format(**meta))
        if meta["partial"]:
            print("Skipped", meta["skipped_count"], "|", ", ".join(meta["skipped"]))
        for row in data["results"]:
            print(row["title"], row["access"], row["starts_at"] or row["date"] + " (time unknown)",
                  "touch tour " + (row["touch_tour_at"] or "unknown"), row["slug"], row["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
