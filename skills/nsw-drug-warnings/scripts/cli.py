#!/usr/bin/env python3
"""Read NSW Health's annual lists of public drug warnings."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.health.nsw.gov.au"
ROOT = "https://" + HOST
SOURCE = ROOT + "/aod/public-drug-alerts/Pages/default.aspx"
OWNER = "NSW Ministry of Health"
LICENCE = "© State of New South Wales NSW Ministry of Health. CC BY 4.0 with exceptions."
NOTE = ("One NSW publication list. Titles only. No indication of current circulation or safety. "
        "Check the linked warning for details.")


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


def read(url):
    data, _, final = nzfetch.fetch_bytes(url, timeout=16, max_bytes=600000, allowed_hosts=[HOST])
    if final.partition("#")[0].rstrip("/").casefold() != url.casefold():
        raise ValueError("Unexpected warning list redirect")
    return data.decode("utf-8-sig")


def visible_page(url):
    return re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", read(url), flags=re.S | re.I)


def heading(page):
    if ("</html>" not in page or re.search(r'class="pagination', page, re.I)
            or re.search(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'>/])""", page, re.I)):
        raise ValueError("Incomplete or paged annual index")
    year, = re.findall(r'<meta content="Public drug warnings - (\d{4}) - Public drug warnings" name="title"', page)
    return int(year)


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", text)).replace("\u200b", "").split())


def parse_warning(item, year, today):
    if re.search(r"""<[^>]*\s(?:hidden\b|aria-hidden\s*=\s*['"]?true\b|"""
                 r"""style\s*=\s*["'][^"']*(?:display\s*:\s*none|visibility\s*:\s*hidden)\b)""", item, re.I):
        raise ValueError("Hidden warning text")
    if re.search(r"<(?:s|strike|del)\b|line-through", item, re.I):
        raise ValueError("Withdrawn text")
    links = re.findall(r'<a href="([^"]+)"', item)
    if len(links) != 1 or len(re.findall(r"<a\b[^>]*\shref\s*=", item, re.I)) != 1:
        raise ValueError("Missing or repeated warning link")
    href = links[0]
    path = re.sub(r"^https?://www\.health\.nsw\.gov\.au", "", html.unescape(href))
    if not re.fullmatch(r"/aod//?public-drug-alerts/pages/[a-z0-9_-]+\.aspx", path, re.I):
        raise ValueError("Unexpected warning URL")
    text = clean(item)
    if "\ufffd" in text:
        raise ValueError("Unreadable warning text")
    match = re.fullmatch(r"(.+?)\s*\[Issued (\d+ [a-zA-Z]+ \d{4})(?:, updated (\d+ [a-zA-Z]+ \d{4}))?\]",
                         text)
    if not match or text.count("[Issued") != 1:
        raise ValueError("Unknown warning date format")
    issued = datetime.strptime(match[2], "%d %B %Y").date()
    update = datetime.strptime(match[3], "%d %B %Y").date() if match[3] else None
    if issued.year != year or not issued <= (update or issued) <= today:
        raise ValueError("Inconsistent warning dates")
    return dict(title=match[1].strip(), issued=issued.isoformat(),
                updated=update.isoformat() if update else None, url=ROOT + path.replace("//", "/"))


def warnings(page, year, today):
    if heading(page) != year:
        raise ValueError("Requested year differs from page heading")
    stamp, = re.findall(r"<div class='lastupdated'>Current as at: ([^<]+)</div>", page)
    as_at = datetime.strptime(stamp, "%A %d %B %Y").date()
    if as_at > today or as_at.strftime("%A") != stamp.split()[0]:
        raise ValueError("Unexpected page date")
    section, = re.findall(r'aria-labelledby="ctl00_PlaceHolderMain_contentc1_label">(.*?)'
                          r'<div id="ContentHtml1Zone2"', page, re.S)
    body, = re.findall(r"<ul>(.*?)</ul>", section, re.S)
    items = re.findall(r"<li\b[^>]*>.*?</li>", body, re.S)
    remaining = re.sub(r"<li\b[^>]*>.*?</li>", "", body, flags=re.S)
    # Allow spacing between entries without stripping wrappers such as <del>.
    remaining = html.unescape(re.sub(r"<br\s*/?>", "", remaining, flags=re.I)).replace("\u200b", "")
    if (len(items) != section.count("<li") or len(items) != section.count("</li>")
            or remaining.strip() or "Issued" in section.replace(body, "")):
        raise ValueError("Incomplete warning list")
    parsed, skipped = [], []
    for pos, item in enumerate(items, 1):
        try:
            if not item.startswith("<li>"):
                raise ValueError("Altered warning entry")
            parsed.append((pos, parse_warning(item, year, today)))
        except ValueError as exc:
            title = clean(item).partition("[")[0].strip()
            skipped.append(dict(position=pos, title=title or None, reason=str(exc)))
    links = Counter(row["url"].casefold() for _, row in parsed)
    rows = []
    for pos, row in parsed:
        if links[row["url"].casefold()] > 1:
            skipped.append(dict(position=pos, title=row["title"], reason="Duplicate warning link"))
        else:
            rows.append(row)
    if not rows:
        raise ValueError("No verifiable warnings on the annual index")
    return rows, as_at.isoformat(), skipped


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", type=int, help="Year linked from the NSW index, default latest published index")
    parser.add_argument("--find", help="Case-insensitive title fragment")
    parser.add_argument("--json", action="store_true")
    url = SOURCE
    try:
        args = parser.parse_args(argv)
        today = today or datetime.now(ZoneInfo("Australia/Sydney")).date()
        year = args.year if args.year is not None else today.year
        if not 2019 <= year <= today.year or (args.find is not None and not plain(args.find)):
            raise Invalid("Choose a listed year from 2019 through this year and nonblank search text")
        page = visible_page(url)
        current = heading(page)
        if current > today.year or current < 2019:
            raise ValueError("Current NSW warning index year cannot be verified")
        if args.year is None:
            year = current
        if year != current:
            paths = re.findall(r'href="(/aod/public-drug-alerts/[Pp]ages/' + str(year) + r'\.aspx)"', page)
            if not paths:
                raise Invalid("No link to the requested archive on the public index")
            path, = paths
            url = ROOT + path
            page = visible_page(url)
        rows, stamp, skipped = warnings(page, year, today)
        latest = max((r["updated"] or r["issued"] for r in rows), default=None)
        note = NOTE
        if skipped:
            note += " Partial list. Latest date covers readable warnings only."
        if stamp < latest:
            note += " Page date predates a listed warning. Use individual issue and update dates."
        if year < today.year:
            note += f" Historical list for {year}."
            if args.year is None:
                note += f" The index has not rolled over to {today.year}. Current warnings unknown."
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=latest)
        meta.update(year=year, page_as_at=stamp, warning=note, listed=len(rows) + len(skipped),
                    skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                    timezone="Australia/Sydney", paging_complete=True)
        selected = [r for r in rows if not args.find or plain(args.find) in plain(r["title"])]
        if not selected and skipped:
            return error_envelope(6, "Cannot verify a title search on an incomplete list. Safety unknown.", meta)
        if not selected:
            return error_envelope(2, "No matching titles in this year. Safety unknown.", meta)
        return result_envelope(selected, dict(meta, total=len(selected), returned=len(selected)))
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 6 if isinstance(exc, nzfetch.UnexpectedReply) else 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network failure. {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Could not verify NSW warnings. {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    result = lookup(argv)
    if "--json" not in argv and result["meta"].get("skipped"):
        print("Skipped", result["meta"]["skipped_count"], result["meta"]["skipped"], file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print("{year} | {returned}/{listed} warnings | page as at {page_as_at} | {timezone}".format(**meta))
        print(meta["warning"])
        for row in result["results"]:
            print(row["title"], "issued", row["issued"], "updated", row["updated"] or "not stated", row["url"])
        print(LICENCE, meta["source_url"], "retrieved", meta["retrieved_at"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
