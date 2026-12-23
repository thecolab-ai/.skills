#!/usr/bin/env python3
"""Read Tauranga City Council's posted wastewater overflow notices."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.tauranga.govt.nz"
INDEX = "https://www.tauranga.govt.nz/services/water/water-faults-and-issues/wastewater-overflow-notifications"
OWNER = "Tauranga City Council"
SCOPE = ("Historical notices on the displayed list only. Archive completeness and current conditions unknown. "
         "No finding on water quality, swimming safety or whether a fault is resolved.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok):
    if not ok:
        raise ValueError("Incomplete, changed or inconsistent overflow notice data.")


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=700000)


def fold(text):
    return " ".join(unicodedata.normalize("NFD", text.casefold()).replace("\u0304", "").split())


def text(raw):
    require(not re.search(r"<(?:s|strike|del|script|style)\b|line-through|\bhidden\b|display\s*:\s*none", raw, re.I))
    value = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())
    require(value and "\ufffd" not in value)
    return value


def single(pattern, raw):
    match, = re.findall(pattern, raw, re.S)
    return match


def visible(page):
    page = re.sub(r"<script\b.*?</script>", "", page, flags=re.S | re.I)
    require(page.rstrip().endswith("</html>") and page.count("</html>") == 1)
    return re.sub(r"<!--.*?-->", "", page, flags=re.S)


def card(raw, now):
    text(raw)
    url, title = single(r'<h3 class="eds_newsCard__title">\s*<a href="([^"]+)"[^>]*>(.*?)</a>\s*</h3>', raw)
    link = re.fullmatch(re.escape(INDEX) + r"/ArtMID/20687/ArticleID/([1-9][0-9]*)/[a-z0-9-]+", url, re.I | re.ASCII)
    title = text(title)
    require(link and title.casefold().startswith("wastewater overflow notification - "))
    event = text(single(r'<span class="EDN_simpleDate">(.*?)</span>', raw))
    when = datetime.strptime(event, "%d/%m/%Y %I:%M %p")
    require(when <= now.replace(tzinfo=None))
    summary = text(single(r"<p>(.*?)</p>", raw))
    stated = single(r"\bon ([0-9]{1,2} [A-Za-z]+ [0-9]{4})\.", summary)
    require(datetime.strptime(stated, "%d %B %Y").date() == when.date() and "wastewater overflow" in summary.casefold())
    category = text(single(r'<div class="newsCategories">(.*?)</div>', raw))
    area, topic = category.split(" | ")
    require(area and topic.casefold() == "wastewater overflow notification")
    return dict(id=link[1], title=title, event_local=when.isoformat(timespec="minutes"),
                area_tag=area, summary=summary, notice_url=url)


def listing(page, now):
    require(page.count("<!--ArticleRepeat:Before:-->") == page.count("<!--ArticleRepeat:After:-->") == 1)
    block = page.split("<!--ArticleRepeat:Before:-->")[1].split("<!--ArticleRepeat:After:-->")[0]
    page = visible(page)
    require(text(single(r'<h1 class="eds_pageTitle">(.*?)</h1>', page)) == "Wastewater overflow notifications")
    require(not re.search(r"""rel=['"]next|pagination|pageLink|edn_pager|/PgrID/""", page, re.I))
    parts = block.split("<!--ArticleTemplate-->")
    require("edn_20687_article_list_wrapper" in parts[0] and len(parts) > 1)
    require(not re.search(r"\bhidden\b|display\s*:\s*none", parts[0], re.I))
    # Template markers delimit slots even if one article disappears.
    # An additional article without its own marker cannot be accounted for.
    slots = [re.sub(r"<!--.*?-->", "", part, flags=re.S).strip() for part in parts[1:]]
    counts = [len(re.findall(r"<article\b", raw, re.I)) for raw in slots]
    require(max(counts) <= 1 and len(re.findall(r"<article\b", page, re.I)) == sum(counts))
    valid, skipped = [], []
    for pos, raw in enumerate(slots, 1):
        try:
            require(raw.startswith("<article ") and raw.endswith("</article>"))
            valid.append((pos, card(raw, now)))
        except ValueError:
            skipped.append(f"card {pos}")
    counts = Counter(row["id"] for _, row in valid)
    rows = []
    for pos, row in valid:
        if counts[row["id"]] != 1:
            skipped.append(f"card {pos} / duplicate ID {row['id']}")
        else:
            rows.append(row)
    require(rows)
    return rows, skipped


def details(page, row, today):
    page = visible(page)
    require(single(r'<link rel="canonical" href="([^"]+)"', page) == row["notice_url"])
    block = single(r'<div class="EDN_article EDN_detailsSimple">(.*?)<div class="EDN_meta-details">', page)
    text(block)
    require(text(single(r"<h2>(.*?)</h2>", block)) == row["title"])
    event = single(r'<strong>Event date:</strong>\s*([^<]+)<a class="export-calendar"', block)
    when = datetime.strptime(event.strip(), "%d/%m/%Y %I:%M %p")
    require(when.isoformat(timespec="minutes") == row["event_local"])
    # Only the visible article metadata supplies the date. Match the entire
    # field and its wrapper to reject corrections or withdrawn dates.
    require(page.count("EDN_meta-details") == 1)
    stamp = single(r'<div class="EDN_meta-details">\s*<div>Posted:\s*<strong>\s*'
                   r'([A-Za-z]{3} [0-9]{1,2}, [0-9]{4})</strong>,\s*</div>\s*</div>', page)
    posted = datetime.strptime(stamp, "%b %d, %Y").date()
    require(when.date() <= posted <= today)
    body = single(r'<div class="EDN_article_content">(.*?)</div>\s*<div class="EDN_clear">', block)
    empty, intro, report, heading, actions, further, _ = re.split(r"<h3>(.*?)</h3>", body, flags=re.S)
    require(not empty.strip() and text(intro) == "Overflow Notification" and text(further) == "Further Information")
    require(text(heading) in ("Current Actions", "Actions Completed"))
    report = text(report)
    require(fold(report).startswith(fold(row["summary"])) and len(fold(report)) > len(fold(row["summary"])))
    return dict(row, posted=posted.isoformat(), report=report, action_heading=text(heading), actions=text(actions))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="text in title, summary or council area tag")
    parser.add_argument("--date", help="event day in New Zealand, YYYY-MM-DD")
    parser.add_argument("--id", help="read one listed notice and its actions")
    parser.add_argument("--json", action="store_true")
    meta = provenance(INDEX, OWNER)
    try:
        args = parser.parse_args(argv)
        if args.search is not None and not fold(args.search):
            raise Invalid("Enter nonblank search text.")
        if args.date is not None:
            try:
                if not re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}", args.date):
                    raise ValueError
                datetime.strptime(args.date, "%Y-%m-%d")
            except ValueError:
                raise Invalid("Use an event date in YYYY-MM-DD format.") from None
        if args.id is not None and (not re.fullmatch("[1-9][0-9]*", args.id) or args.search or args.date):
            raise Invalid("Supply a listed numeric ID without other filters.")
        page = fetch(INDEX)
        now = datetime.now(NZ)
        rows, skipped = listing(page, now)
        selected = [r for r in rows if (not args.date or r["event_local"][:10] == args.date)
                    and (not args.search or any(fold(args.search) in fold(r[f]) for f in ("title", "area_tag", "summary")))]
        if args.id:
            selected = [r for r in rows if r["id"] == args.id]
            if not selected:
                if skipped:
                    raise ValueError("ID unavailable on a partial list.")
                raise Invalid("ID not found on the displayed list.")
            row, = selected
            selected = [details(fetch(row["notice_url"]), row, datetime.now(NZ).date())]
        meta = provenance(INDEX, OWNER, licence="© Tauranga City Council. Personal non-commercial information only.",
                          latest_data=max(r["event_local"] for r in rows))
        meta.update(scope=SCOPE, timezone="Pacific/Auckland", total=len(rows)+len(skipped), returned=len(selected),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, no_match=not selected and not skipped,
                    paging_complete=True, archive_total=None)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Tauranga notices: {exc}", meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(m["returned"], "of", m["total"], "listed. Pacific/Auckland.", m["scope"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        if m["no_match"]:
            print("No matching notice on this list.")
        for row in data["results"]:
            print(row["id"], row["event_local"], row["title"], "Area tag", row["area_tag"], sep=" | ")
            print(row.get("report", row["summary"]))
            if "posted" in row:
                print("Posted", row["posted"], row["action_heading"], row["actions"], sep=" | ")
            print(row["notice_url"])
        print(m["licence"], INDEX, "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
