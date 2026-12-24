#!/usr/bin/env python3
"""Read the first consultation index page for a New Zealand council."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit, quote

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SITES = {
    "whangarei": ("Whangārei District Council",
                  ("https://www.wdc.govt.nz/Whats-new/Have-your-say/Current-Consultations", "Current consultations and engagement"),
                  ("https://www.wdc.govt.nz/Whats-new/Have-your-say/Closed-Consultations", "Closed consultations and engagement")),
    "palmerston-north": ("Palmerston North City Council",
                         ("https://www.pncc.govt.nz/Have-your-say", "Have your say"),
                         ("https://www.pncc.govt.nz/Have-your-say/Closed-consultations", "Closed consultations")),
    "horowhenua": ("Horowhenua District Council",
                   ("https://www.horowhenua.govt.nz/Council/Participate/Have-your-say", "Have your say"),
                   ("https://www.horowhenua.govt.nz/Council/Participate/Have-your-say/Closed-Consultations", "Closed Consultations")),
}
WARNING = ("First page only. These are index labels. Even current listings may have passed deadlines. "
           "Index update date, current submission status and decisions unknown. "
           "Keep closing text and summaries together. Missing years and times are unknown.")
EMPTY = "No results found. Please try searching again."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(markup):
    value = html.unescape(re.sub(r"<[^>]*>", " ", markup)).replace("\u200b", "")
    return " ".join(value.split())


def require(ok):
    if not ok:
        raise ValueError("Unexpected council index")


def parse_card(card, url, quick):
    link, = re.findall(r'<a href="([^"]+)"', card)
    link = html.unescape(link)
    require(link.startswith("https://" + urlsplit(url).hostname + "/"))
    title, = re.findall(r'<h2 class="list-item-title">(.*?)</h2>', card, re.S | re.I)
    summary, = re.findall(r"<p>(.*?)</p>", card, re.S)
    notes = re.findall(r'<p class="submission-closing (?:date-expired )?small-text">(.*?)</p>', card, re.S)
    require(len(notes) == int(not quick) and clean(title) and clean(summary))
    if notes:
        require(clean(notes[0]))
    return dict(title=clean(title), closing_text=clean(notes[0]) if notes else None,
                summary=clean(summary), url=quote(link, safe=":/?&=.%#-"))


def parse(page, url, heading, quick):
    require(page.rstrip().endswith("</html>"))
    page = re.sub(r"<!--.*?-->|<script\b.*?</script>", "", page, flags=re.S | re.I)
    section = page[page.rfind("<h1"):]
    require(clean(section.split("</h1>", 1)[0]) == heading and "\ufffd" not in section)
    if not quick:
        require("Search Consultations" in section)
        section = section.split("Search Consultations")[0]
    cards = re.findall(r"<article>(.*?)</article>", section, re.S)
    count = len(cards)
    require(count == section.count("list-item-title") == section.count("<article")
            == section.count("list-item-container"))
    if not quick and EMPTY in section:
        require(not count and "no-item-text" in section and "listing-results" not in section
                and "pagination" not in section)
        return [{"notice": EMPTY}], 0, None
    require(count and EMPTY not in section)
    if quick:
        require("oc-quick-list-stream" in section and count == section.count('role="listitem"'))
        require(not re.search(r"""pagination|rel=['"]next|load more|next page|[?&]page=""", section, re.I))
        total, pages = None, None
    else:
        require("current-consultation-list-container" in section)
        raw_total, = re.findall(r"(\d+) Result\(s\) Found", section)
        raw_pages, = re.findall(r"Page 1 of (\d+)", section)
        total, pages = int(raw_total), int(raw_pages)
        require(total > 0 and count == min(total, 10) and pages == (total + 9) // 10)
    rows = [parse_card(card, url, quick) for card in cards]
    require(len({row["url"] for row in rows}) == count)
    return rows, total, pages


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SITES)
    parser.add_argument("--closed", action="store_true", help="use the closed consultation index")
    parser.add_argument("--json", action="store_true")
    owner, (url, _), _ = SITES["whangarei"]
    try:
        args = parser.parse_args(argv)
        owner, current, closed = SITES[args.council]
        url, heading = closed if args.closed else current
        page = nzfetch.fetch_text(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1_000_000)
        rows, total, pages = parse(page, url, heading, args.council == "horowhenua")
        meta = provenance(url, owner, licence="© " + owner + ". See council terms for reuse.")
        meta.update(index=heading, total=total, returned=sum("title" in row for row in rows),
                    page=1, pages=pages, paging_complete=pages in (None, 1),
                    partial=total is None or total > len(rows), timezone="Pacific/Auckland", warning=WARNING)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network error: {exc}", provenance(url, owner), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Missing or changed consultation index. Listings unknown.", provenance(url, owner))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(meta["licence"], meta["index"], meta["source_url"], "retrieved", meta["retrieved_at"])
        print(f"{meta['returned']} shown | total {meta['total'] if meta['total'] is not None else 'unknown'}",
              "| Partial coverage" if meta["partial"] else "| All indexed results shown")
        print(WARNING, "Pacific/Auckland")
        for row in data["results"]:
            if "notice" in row:
                print(row["notice"])
            else:
                print(row["title"], "|", row["closing_text"] or "No separate closing label")
                print(row["summary"], row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
