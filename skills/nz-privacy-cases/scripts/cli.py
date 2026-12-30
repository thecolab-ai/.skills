#!/usr/bin/env python3
"""Read one NZ Privacy Commissioner case notes or decision summaries page."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.privacy.org.nz"
BASE = "https://" + HOST
ROOT = "/resources-and-learning/"
SECTIONS = {"notes": ("case-notes-and-court-decisions", "Case notes"),
            "tribunal": ("tribunal-decisions", "Tribunal decisions"),
            "court": ("court-decisions", "Court decisions")}
OWNER = "Office of the Privacy Commissioner"
NOTE = ("Dates belong to index entries and can differ from case dates. Only this page was searched. "
        "Pages may overlap or change. Total is the displayed index count, unique coverage unknown.")
SIZE = 20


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


def require(ok):
    if not ok:
        raise ValueError("Unexpected privacy index")


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def request_key(url):
    parts = urlsplit(url)
    return (parts.scheme, parts.netloc, parts.path.removesuffix("/"),
            parse_qs(parts.query, keep_blank_values=True, errors="strict"))


def section_path(section):
    return ROOT + SECTIONS[section][0] + "/"


def parse(page, section, number):
    require(page.rstrip().endswith("</html>") and "\ufffd" not in page)
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    label, = re.findall(r'<h3 class="pull-left">Latest in ([^<]+)</h3>', page)
    require(label.strip() == SECTIONS[section][1])
    counts, = re.findall(r'<p class="pull-right">Displaying (\d+) - (\d+) of (\d+)</p>', page)
    start, end, total = map(int, counts)
    pages = max(1, (total + SIZE - 1) // SIZE)
    if not total:
        require(start == end == 0 and not re.search(
            r"<article|<h4|[?&]start=|unavailable|unable to load|maintenance|failed to load|access denied", page, re.I))
        if number != 1:
            raise Invalid("No further pages")
    else:
        require(number <= pages and start == 1 + (number - 1) * SIZE and end == min(total, number * SIZE))
    if number == pages:
        require(not re.search(r"""\srel\s*=\s*(?:["'][^"'<>]*\s|["']?)next(?=[\s"'/>])""", page, re.I))
    path = section_path(section)
    require(page.count('class="pagination clear"') == int(pages > 1))
    if pages > 1:
        current, = re.findall(r'<li class="active"><a class="disabled">(\d+)</a></li>', page)
        require(int(current) == number)
        for key, offset in (("prev", start - 1 - SIZE), ("next", end)):
            links = re.findall(rf'<li class="{key}"><a [^>]+href="([^"]+)"', page)
            if 0 <= offset < total:
                require(links == [path + "?start=" + str(offset)])
            else:
                require(not links and page.count(f'<li class="{key} disabled">') == 1)
    cards = re.findall(r'<article class="(?:odd|even)">(.*?)</article>', page, re.S)
    require(len(cards) == page.count('<article class=') == (end - start + 1 if total else 0))
    # A repeated link cannot identify which case the heading describes.
    heading = re.compile(r'<h4><a href="([^"]+)"[^>]*>(.*?)</a></h4>', re.S)
    links = Counter(url for card in cards for url, _ in heading.findall(card))
    rows, skipped = [], []
    previous = datetime.now(NZ).date()
    for index, card in enumerate(cards, start):
        try:
            (link, title), = heading.findall(card)
            require(links[link] == 1 and re.fullmatch(path + r"[a-z0-9-]+/", link))
            summary, = re.findall(r"<p>(.*?)</p>", card, re.S)
            require(clean(title) and clean(summary))
            (stamp, printed), = re.findall(r'<time datetime="([^"]*)">([^<]*)</time>', card)
            listed = None
            if stamp or printed.strip():
                day = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").date()
                require(day <= previous and day == datetime.strptime(printed.strip(), "%d %B %Y").date())
                previous = day
                listed = day.isoformat()
        except ValueError:
            label = clean(card.partition("</header>")[0])[:140] or "unknown title"
            skipped.append(f"entry {index} ({label})")
            continue
        rows.append(dict(title=clean(title), listed=listed, excerpt=clean(summary), url=BASE + link))
    return rows, dict(total=total, start=start, end=end, page=number, pages=pages,
                      next_page=number + 1 if number < pages else None, partial=pages > 1 or bool(skipped),
                      page_count=len(cards), skipped=skipped, skipped_count=len(skipped),
                      paging_complete=pages == 1, section=section,
                      note=NOTE if total else NOTE + " No entries listed. Other cases may exist.")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", choices=SECTIONS)
    parser.add_argument("--page", type=int, default=1, help="Index page starting at 1")
    parser.add_argument("--contains", help="Title or excerpt substring on this page, ignoring case")
    parser.add_argument("--json", action="store_true")
    url = BASE + section_path("notes")
    try:
        args = parser.parse_args(argv)
        if not 1 <= args.page <= 1000 or (args.contains is not None and not plain(args.contains)):
            raise Invalid("Use page 1 to 1000 and a nonblank search term.")
        url = BASE + section_path(args.section)
        if args.page > 1:
            url += "?start=" + str((args.page - 1) * SIZE)
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000)
        if request_key(final) != request_key(url):
            raise ValueError("Redirect changed the requested page or query")
        page = raw.decode("utf-8")
        rows, info = parse(page, args.section, args.page)
        term = plain(args.contains)
        matches = [r for r in rows if term in plain(r["title"]) or term in plain(r["excerpt"])]
        meta = provenance(url, OWNER, licence="CC BY 3.0 NZ for Office-created material", latest_data=max((r["listed"] for r in rows if r["listed"]), default=None))
        meta.update(info, returned=len(matches))
        if not matches and info["skipped"]:
            return error_envelope(6, "Cannot verify matches on an incomplete page.", meta)
        if info["total"] and not matches:
            return error_envelope(2, "No matching titles or excerpts on this page.", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Network error accessing the privacy index: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Privacy index page missing, incomplete or changed.", provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    out = run(argv)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif "error" in out:
        print(out["error"]["message"], file=sys.stderr)
    else:
        m = out["meta"]
        print(OWNER, SECTIONS[m["section"]][1], f"page {m['page']}/{m['pages']}, "
              f"{m['returned']} matches in entries {m['start']}–{m['end']} of {m['total']}")
        print(m["note"])
        for row in out["results"]:
            print(row["listed"] or "date unknown", row["title"], row["url"], sep=" | ")
            print(row["excerpt"])
        print(m["source_url"], "retrieved", m["retrieved_at"])
    if "--json" not in argv and out["meta"].get("skipped"):
        print("Skipped", out["meta"]["skipped_count"], *out["meta"]["skipped"], file=sys.stderr)
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
