#!/usr/bin/env python3
"""Read Hamilton City Libraries locations and displayed hours without inferring dates."""
import argparse
import calendar
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Hamilton City Libraries"
HOST = "hamiltonlibraries.co.nz"
BASE = "https://" + HOST
INDEX = BASE + "/location-and-hours"
SITEMAP = BASE + "/sitemap.xml/sitemap/SilverStripe-CMS-Model-SiteTree/1"
HOLIDAY = BASE + "/about/christmas-and-new-year-hours"
CREDIT = "© Hamilton City Libraries. No open licence identified."
NOTE = ("Weekday panels have no week dates and can mix holiday and regular hours. "
        "Check the branch title, dated notices and site alerts together. "
        "Hours on a particular date and live opening status remain unconfirmed.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(s):
    plain = unicodedata.normalize("NFD", s.casefold())
    return " ".join("".join(c for c in plain if not unicodedata.combining(c)).split())


def text(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=850_000)


def timestamps(xml, today):
    root = ET.fromstring(xml)
    if not root.tag.endswith("}urlset"):
        raise ValueError("Unexpected sitemap")
    found = {}
    for entry in root:
        url = entry.findtext("{*}loc", "")
        if url in (INDEX, HOLIDAY) or url.startswith(INDEX + "/"):
            stamp = entry.findtext("{*}lastmod", "")
            try:
                dt = datetime.fromisoformat(stamp)
                if dt.tzinfo and dt.date() <= today:
                    found[url] = stamp
            except ValueError:
                pass
    return found


def content(page, url):
    if (f'property="og:url" content="{url}"' not in page or "</html>" not in page
            or re.search(r"""rel=['"]next|class="pagination""", page, re.I)):
        raise ValueError("Unexpected, truncated or paginated library page")
    main, = re.findall(r'<main id="main-content"[^>]*>(.*?)</main>', page, re.S)
    return main


def damaged(raw):
    return "\ufffd" in text(raw) or re.search(r"<(?:s|strike|del)\b|line-through", raw, re.I)


def directory(page):
    main = content(page, INDEX)
    if "<h1>Locations and hours</h1>" not in main:
        raise ValueError("Missing locations heading")
    cards = main.split('<h2 class="h5">')[1:]
    if not cards or len(cards) != main.count("Hours and more information"):
        raise ValueError("Changed branch card layout")
    rows, skipped = [], []
    for i, card in enumerate(cards, 1):
        segment = card.split("Hours and more information", 1)[0]
        title, _, rest = segment.partition("</h2>")
        try:
            path, = re.findall(r'href="(/location-and-hours/[a-z0-9-]+)"', segment)
            aliases = re.findall(r'<p class="h6">(.*?)</p>', rest, re.S)
            address, = re.findall(r'fa-map-marker-alt[^<]+</i>\s*<a\b[^>]*>(.*?)</a>', rest, re.S)
            if not text(title) or not text(address) or damaged(segment):
                raise ValueError("Unreadable branch card")
            rows.append(dict(branch=text(title), other_name=text(aliases[0]) if aliases else None,
                             address=text(address), source_url=BASE + path))
        except ValueError:
            skipped.append(f"directory card {i}: {text(title)[:100] or 'unknown branch'}")
    if not rows or len({r["source_url"] for r in rows}) != len(rows):
        raise ValueError("No verifiable branches or duplicate links")
    return rows, skipped


def alerts(page, stamps):
    result = []
    for block in re.split(r'id="alert-banner-\d+"', page)[1:]:
        block = block.split("<button", 1)[0]
        title, = re.findall(r"<p\b[^>]*>(.*?)</p>", block, re.S)
        link = re.search(r'href="(/[\w/-]+)"', block)
        url = BASE + link[1] if link else None
        if not text(title) or damaged(title):
            raise ValueError("Unreadable site alert")
        item = dict(notice=text(title), source_url=url)
        if url == HOLIDAY:
            main = content(fetch(url), url)
            body, = re.findall(r'<div class="[^"]*default-list">(.*?)</div>', main, re.S)
            lines = [text(line) for line in re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S)]
            if (not lines or not all(lines) or len(lines) != body.count("</p>") or damaged(body)
                    or not any("December" in line for line in lines) or not any("January" in line for line in lines)):
                raise ValueError("Incomplete holiday notice")
            item.update(page_modified=stamps.get(url), details=lines,
                        warning="Keep the dates as printed. Do not infer a holiday year from the page timestamp.")
        result.append(item)
    return result


def hours(page, row, today):
    main = content(page, row["source_url"])
    name, = re.findall(r"<h1>(.*?)</h1>", main, re.S)
    if text(name) != row["branch"]:
        raise ValueError("Branch name changed")
    panel, = re.findall(r'<ul class="bg-hcl-mint rounded-4xl[^"]*">(.*?)</ul>', main, re.S)
    cells = re.findall(r"<li\b[^>]*>.*?</li>", panel, re.S)
    if len(cells) != 7 or panel.count("<li") != 7 or panel.count("</li>") != 7:
        raise ValueError("Missing weekday panel")
    days, exceptions, problems = [], [], []
    clock = r"(?:1[0-2]|[1-9])(?:[.:][0-5][0-9])?[ap]m"
    for weekday, cell in zip(calendar.day_name, cells):
        values = [text(value) for value in re.findall(r"<span\b[^>]*>(.*?)</span>", cell, re.S)]
        if (len(values) not in (2, 3) or values[0] != weekday or not all(values) or damaged(cell)
                or not re.fullmatch(rf"Closed|{clock} [-–] {clock}", values[1], re.I)
                or text(cell) != " ".join(values)):
            problems.append(f"Unreadable {weekday} row")
            continue
        days.append(dict(day=weekday, hours=values[1], note=values[2] if len(values) == 3 else None))
    pairs = re.findall(r'<p class="font-bold">(.*?)</p>\s*<p>(.*?)</p>', main, re.S)
    if len(pairs) != main.count("fa-exclamation-circle"):
        raise ValueError("Changed closure notice layout")
    for date_text, condition in pairs:
        printed = text(date_text)
        warning = None
        try:
            day = datetime.strptime(printed, "%A %d %B %Y").date()
            if printed.split()[0] != day.strftime("%A"):
                warning = "Weekday and date disagree. Date unknown."
            elif day < today:
                warning = "Published date has passed."
        except ValueError:
            warning = "Cannot verify published date."
        if damaged(date_text + condition) or not text(condition):
            problems.append(f"Unreadable closure notice {printed}")
            continue
        exceptions.append(dict(date_label=printed, notice=text(condition), warning=warning))
    if not days:
        raise ValueError("No readable weekday hours")
    row.update(weekday_panel=days, dated_notices=exceptions)
    return problems


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--branch", help="include hours for matching branch names")
    parser.add_argument("--json", action="store_true")
    meta = provenance(INDEX, OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        term = fold(args.branch or "")
        if args.branch is not None and not term:
            raise Invalid("Supply a branch name")
        page = fetch(INDEX)
        today = nztime.now().date()
        branches, skipped = directory(page)
        selected = [r for r in branches if term in fold(r["branch"]) or term in fold(r["other_name"] or "")]
        if not selected:
            if skipped:
                raise ValueError("No verified match in partial branch list")
            raise Invalid("No matching branch. Omit --branch for all names.")
        total = len(branches) + len(skipped)
        stamps = timestamps(fetch(SITEMAP), today)
        notices = alerts(page, stamps)
        warnings = []
        for url in [INDEX] + [n["source_url"] for n in notices if n["source_url"] == HOLIDAY]:
            stamp = stamps.get(url)
            if not stamp or (today - datetime.fromisoformat(stamp).date()).days > 365:
                warnings.append(f"Page date unknown or over a year old: {url}")
        for row in selected:
            url = row["source_url"]
            stamp = row["page_modified"] = stamps.get(url)
            if not stamp or (today - datetime.fromisoformat(stamp).date()).days > 365:
                warnings.append(f"Page date unknown or over a year old: {url}")
            if term:
                try:
                    issues = hours(fetch(url), row, today)
                    skipped.extend(f"{row['branch']}: {issue}" for issue in issues)
                    if any(n["warning"] for n in row["dated_notices"]):
                        warnings.append(f"{row['branch']}: check dated notices for conflicts or past dates.")
                except ValueError as exc:
                    skipped.append(f"{row['branch']}: hours unknown ({exc})")
        meta.update(latest_data=stamps.get(INDEX), sitemap_url=SITEMAP, local_date=today.isoformat(),
                    timezone="Pacific/Auckland", total=total, returned=len(selected), alerts=notices,
                    partial=bool(skipped or warnings), skipped=skipped, skipped_count=len(skipped),
                    warnings=warnings, note=NOTE, paging_complete=True)
        if term and not any("weekday_panel" in r for r in selected):
            raise ValueError("No verifiable hours for the matching branches")
        return result_envelope(selected, meta)
    except (ValueError, ET.ParseError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(INDEX, m["retrieved_at"], data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(CREDIT, INDEX, "retrieved", m["retrieved_at"])
        print("Directory modified", m["latest_data"] or "unknown", "|", m["local_date"], m["timezone"])
        print(m["returned"], "of", m["total"], "locations on one page.", NOTE)
        for issue in m["skipped"] + m["warnings"]:
            print("Partial.", issue)
        for alert in m["alerts"]:
            print(alert["notice"], alert["source_url"] or "")
            if "details" in alert:
                print("Modified", alert["page_modified"] or "unknown", alert["warning"])
                print(*alert["details"], sep="\n")
        for r in data["results"]:
            print(r["branch"], r["other_name"] or "", r["address"], sep=" | ")
            print(r["source_url"], "modified", r["page_modified"] or "unknown")
            for notice in r.get("dated_notices", []):
                print(notice["date_label"], notice["notice"], notice["warning"] or "")
            for day in r.get("weekday_panel", []):
                print(day["day"], day["hours"], day["note"] or "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
