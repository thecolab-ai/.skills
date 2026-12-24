#!/usr/bin/env python3
"""Find public MĀORI+ programme links by reo category for personal use."""
import html
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

OWNER = "Whakaata Māori"
HOST = "www.maoriplus.co.nz"
BASE = "https://www.maoriplus.co.nz"
URL = BASE + "/categories/"
CATEGORIES = {"beginner": "Beginner Reo", "intermediate": "Intermediate Reo",
              "advanced": "Advanced Reo", "learning": "Language Learning"}
WARNING = ("Personal non-commercial use only. Listed show pages only. Catalogue publication "
           "dates do not indicate broadcast times. Page freshness, access, regional restrictions "
           "and episode availability unknown.")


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


def fold(value):
    text = plain(value)
    return " ".join(re.findall(r"\w+", text))


def stamp(value):
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("Missing UTC date")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def parse(page, category, now):
    expected = URL + category.lower().replace(" ", "-")
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    if canonical != expected or "</html>" not in page or "\ufffd" in page:
        raise ValueError("Unexpected or truncated category")
    markup = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S)
    if (f">{category}</h2>" not in markup or re.search(r"load more|show more", markup, re.I)):
        raise ValueError("Changed or paginated category")
    empty_page.no_next_page(page)
    links = re.findall(r'<a href="(/show/[^"]+)"><picture>', markup)
    if len(links) != markup.count("<picture>"):
        raise ValueError("Incomplete show links")

    # The poster anchors have no title text. Read the matching public
    # show list from the same streamed HTML without running JavaScript.
    chunks = re.findall(r'self\.__next_f\.push\((\[1,.*?\])\)</script>', page, re.S)
    stream = "".join(json.loads(chunk)[1] for chunk in chunks)
    if stream.count('"shows":[') != 1:
        raise ValueError("Missing or repeated show list")
    shows, _ = json.JSONDecoder().raw_decode(stream.split('"shows":', 1)[1])
    if not isinstance(shows, list) or len(shows) != len(links):
        raise ValueError("Show count mismatch")
    if not shows:
        empty_page.check(page, notice=category)
        return [], []
    rows, skipped, seen = [], [], set()
    for path, show in zip(links, shows):
        if not isinstance(show, dict) or path != "/show/" + show["slug"]:
            raise ValueError("Changed programme or poster link")
        title = show.get("title")
        title = title.strip() if isinstance(title, str) else ""
        try:
            valid = (title and path not in seen and re.fullmatch(r"/show/[a-z0-9-]+", path)
                     and show["type"] == "show" and show["active"] is True
                     and stamp(show["publishDate"]) <= now
                     and (show["unpublishDate"] is None or stamp(show["unpublishDate"]) > now))
        except (ValueError, KeyError, TypeError):
            valid = False
        if not valid:
            skipped.append(title or path)
            continue
        seen.add(path)
        rows.append(dict(title=title, url=BASE + path, catalogue_published=show["publishDate"]))
    if not rows:
        raise ValueError("No verifiable catalogue entries")
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("category", choices=CATEGORIES)
    parser.add_argument("--query", help="Title fragment ignoring case and macrons")
    parser.add_argument("--json", action="store_true")
    url, retry = URL, None
    try:
        args = parser.parse_args(argv)
        if args.query is not None and not fold(args.query):
            raise Invalid("Empty title filter")
        category = CATEGORIES[args.category]
        url += category.lower().replace(" ", "-")
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1500000, same_page=True)
        if final != url:
            raise ValueError("Unexpected category redirect")
        rows, skipped = parse(raw.decode("utf-8"), category, datetime.now(timezone.utc))
        matches = [r for r in rows if not args.query or fold(args.query) in fold(r["title"])]
        meta = provenance(url, OWNER, licence="Māori Television Service. Personal non-commercial use only.",
                          latest_data=max((r["catalogue_published"] for r in rows), key=stamp, default=None))
        notice = f" Partial list. Skipped {len(skipped)}: " + ", ".join(skipped) if skipped else ""
        meta.update(total=len(rows) + len(skipped), returned=len(matches), category=category,
                    paging_complete=True, partial=bool(skipped), skipped_count=len(skipped),
                    skipped=skipped, warning=WARNING + notice)
        if not rows:
            meta["warning"] += " No shows listed in this category. Other programmes are unknown."
        elif not matches:
            return error_envelope(6 if skipped else 2, "No matching verified title on this page." + notice, meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        code, message = 6, f"Cannot verify MĀORI+ category: {exc}"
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
        print("{returned} of {total} | {category} | {warning}".format(**meta))
        for row in data["results"]:
            print(row["title"], row["catalogue_published"], row["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
