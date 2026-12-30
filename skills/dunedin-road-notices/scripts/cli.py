#!/usr/bin/env python3
"""Find planned closure notices on Dunedin City Council's public list."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://www.dunedin.govt.nz/news-and-events/public-notices/notified-road-closures"
OWNER = "Dunedin City Council"
ZONE = "Pacific/Auckland"
LICENCE = "Council copyright. Request permission and credit the source."
WARNING = ("Outer notice windows only. Work may be intermittent or vary by street. Check individual notices. "
           "Live access and unplanned closures unknown. Missing entries do not mean open.")
CARD = '<div class="search-result event-list">'
HIDDEN = re.compile(r"<(?:del|strike|s|template|style)\b|<[^>]*(?:\shidden\b|aria-hidden=.true|"
                    r"display\s*:\s*none|visibility\s*:\s*hidden|line-through)|\ufffd", re.I)

# The rel attribute can contain several space-separated link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)
PAGE_LINK = re.compile(r"""<a\b[^>]*\shref\s*=\s*["']?[^"'\s>]*(?:\?|&(?:amp;)?)page=\d""", re.I)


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def street_text(text):
    suffixes = {"st": "street", "rd": "road", "dr": "drive", "ave": "avenue", "cres": "crescent"}
    return re.sub(r"(?<=\s)(st|rd|dr|ave|cres)\b\.?", lambda m: suffixes[m[1]], plain(text))


def article(page, today):
    if "</html>" not in page or NEXT_LINK.search(page) or PAGE_LINK.search(page):
        raise ValueError("Incomplete or paginated page")
    stamp, = re.findall(r'<div class="article-date">Last updated: ([^<]+)</div>', page)
    updated = datetime.strptime(stamp, "%d %b %Y %I:%M%p")
    _, main = page.split("<!-- Main Body -->")
    body, _ = main.split("<!-------------Article_only_page--------------->")
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    if updated.date() > today or re.search(r"<!--|pagination|<script|<iframe", body, re.I):
        raise ValueError("Unexpected update or changed page")
    return body, updated


def window(when):
    start, separator, end = when.replace("Sept ", "Sep ").partition(" - ")
    pattern = "%b %d, %Y %I:%M %p"
    first = datetime.strptime(start, pattern)
    if not separator:
        return first, None
    if "," in end:
        last = datetime.strptime(end, pattern)
    else:
        last = datetime.combine(first.date(), datetime.strptime(end, "%I:%M %p").time())
    if last <= first:
        raise ValueError("Invalid notice window")
    return first, last


def notice(card, now):
    if HIDDEN.search(card) or any(card.count(key) != 1 for key in ("<h3", "When:", "Where:")):
        raise ValueError("Incomplete or withdrawn notice")
    (url, title), = re.findall(r'<h3><a href="([^"]+)">(.*?)</a></h3>', card, re.S)
    when, = re.findall(r"<strong>When: </strong>([^<]+)</p>", card)
    where, = re.findall(r"<strong>Where: </strong>([^<]+)</p>", card)
    if (not re.fullmatch(re.escape(URL) + r"/[a-z0-9,-]+", url) or not clean(title) or not clean(where)
            or not re.search(r"</p>\s*</div>\s*</div>\s*</div>\s*$", card)):
        raise ValueError("Changed notice or missing location")
    start, end = window(clean(when))
    phase = "end unknown" if end is None else "past" if end <= now else "future" if start > now else "within window"
    return dict(title=clean(title), location=clean(where), url=url, when=clean(when),
                start_local=start.isoformat(timespec="minutes"), end_local=end.isoformat(timespec="minutes") if end else None,
                window_timing=phase)


def listing(page, now, skipped=None):
    body, updated = article(page, now.date())
    _, content = body.split('<div class="search-results events-full-list">')
    cards, close = content.rsplit("</div>", 1)
    prefix, *items = re.split(r'(?=<div\b[^>]*\bclass="search-result event-list")', cards)
    if prefix.strip() or close.strip() or content.count("event-list") != len(items):
        raise ValueError("Unexpected notice index structure")
    rows = []
    if skipped is None:
        skipped = []
    links = Counter(re.findall(r'<h3><a href="([^"]+)"', cards))
    for i, card in enumerate(items, 1):
        try:
            row = notice(card, now)
            if links[row["url"]] != 1:
                raise ValueError("Duplicate link")
            rows.append(row)
        except ValueError:
            title = re.search(r"<h3\b[^>]*>(.*?)</h3>", card, re.S)
            label = clean(title[1]) if title else ""
            skipped.append(f"notice {i} / {label or 'unknown title'}")
    if not rows:
        raise ValueError("No verifiable notices on the index")
    return rows, updated


def details(page, row, today):
    body, updated = article(page, today)
    if HIDDEN.search(body):
        raise ValueError("Unreadable or withdrawn notice text")
    description, table = body.split("<h5>Details for ")
    title, fields = table.split("</h5>")
    values = re.findall(r"<th>([^<]+)</th>\s*<td>(.*?)</td>", fields, re.S)
    if (clean(title) != row["title"] or [(k, clean(v)) for k, v in values] !=
            [("When", row["when"]), ("Where", row["location"])] or not fields.strip().endswith("</table>")):
        raise ValueError("Notice and index disagree")
    if re.search(r"<(?:img|a|object|table)\b", description, re.I):
        raise ValueError("Notice has additional material. Check the original page.")
    lines = [clean(p) for p in re.split(r"</(?:li|p)>|<br\s*/?>", description) if clean(p)]
    if not lines:
        raise ValueError("Empty notice")
    return dict(notice_lines=lines, notice_updated_local=updated.isoformat(timespec="minutes"))


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.dunedin.govt.nz"}, timeout=15, max_bytes=2_000_000)
    if final not in (url, url + "/"):
        raise ValueError("Unexpected redirect away from the requested page.")
    return body.decode("utf-8")


def lookup(find=None, day=None, detail=False):
    if find is not None and not plain(find):
        raise Invalid("Enter text to find")
    if day is not None:
        try:
            date = datetime.strptime(day, "%Y-%m-%d").date()
            after = date + timedelta(days=1)
            if day != date.isoformat():
                raise ValueError
        except (ValueError, OverflowError):
            raise Invalid("Use a local date YYYY-MM-DD") from None
    now = datetime.now(NZ).replace(tzinfo=None)
    skipped = []
    rows, updated = listing(fetch(URL), now, skipped)
    term, expanded = plain(find), street_text(find)
    candidates = []
    for row in rows:
        text = row["title"] + " " + row["location"]
        if not term or term in plain(text) or expanded in street_text(text):
            candidates.append(row)
    missing = [r["title"] for r in candidates if r["end_local"] is None]
    warning = WARNING
    if skipped:
        warning += f" Partial index. Skipped {len(skipped)}: " + ", ".join(skipped) + "."
    if (now.date() - updated.date()).days > 90:
        warning += " Notice index over 90 days old. Confirm closures with the council."
    if missing:
        warning += f" {len(missing)} with no end time. Only the start day is matched: " + ", ".join(missing) + "."
    matches = [r for r in candidates if (not day or
               (r["start_local"][:10] == day if r["end_local"] is None else
                r["start_local"] < after.isoformat() and r["end_local"] > day + "T00:00"))]
    if day:
        uncertain = [r["url"] for r in candidates if not r["end_local"] and r["start_local"][:10] < day]
        if uncertain:
            warning += " Later dates may appear in the notice. Check --detail without --date: " + ", ".join(uncertain)
    if not matches:
        if skipped:
            raise ValueError("Cannot verify a match on the incomplete index. " + warning)
        raise Invalid("No matching index entry. Access unknown. Try fewer filters. " + warning)
    if detail and matches:
        if len(matches) != 1:
            raise Invalid("Narrow filters to one entry for --detail")
        matches[0].update(details(fetch(matches[0]["url"]), matches[0], now.date()))
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=updated.date().isoformat())
    meta.update(total=len(rows) + len(skipped), returned=len(matches), paging_complete=True, timezone=ZONE,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                index_updated_local=updated.isoformat(timespec="minutes"), warning=warning)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--find", help="substring of title or location")
    parser.add_argument("--date", help="local day overlapping the listed window, YYYY-MM-DD")
    parser.add_argument("--detail", action="store_true", help="read the matching notice, requires one match")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.find, args.date, args.detail)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        message = f"Notices unknown. {exc}"
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}. Notices unknown."
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']}/{meta['total']} entries | {ZONE} | index updated {meta['index_updated_local']}")
        print(meta["warning"])
        for row in data["results"]:
            print(row["title"], row["location"], row["when"], row["window_timing"], row["url"], sep=" | ")
            if "notice_lines" in row:
                print("Notice updated", row["notice_updated_local"])
                print(*row["notice_lines"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
