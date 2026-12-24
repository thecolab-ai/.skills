#!/usr/bin/env python3
"""Read one financial year of Fair Work Ombudsman enforceable undertakings."""
import argparse
import unicodedata
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch

OWNER = "Fair Work Ombudsman"
SITE = "https://www.fairwork.gov.au"
ROOT = SITE + "/about-us/compliance-and-enforcement/enforceable-undertakings"
LICENCE = ("© Fair Work Ombudsman www.fairwork.gov.au · Attribution-NonCommercial 4.0 International "
           "https://creativecommons.org/licenses/by-nc/4.0/legalcode.en · Extracted, reformatted "
           "and optionally filtered. Exclusions apply. https://www.fairwork.gov.au/website-information/copyright")
NOTE = ("Published entries only. Further updates unknown. Headings can cover multiple entities. "
        "Dollar amounts are AUD. Keep qualifications in the summary. No current compliance finding.")
MONTHS = "January February March April May June July August September October November December".split()


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def record(name, block, year, updated):
    heading = clean(name)
    prefix = block.split("<a ", 1)[0]
    content = clean(re.sub(r"</p>", " ", prefix))
    match = re.fullmatch(r"Date of undertaking: ([A-Za-z]+) (\d{4}) (.+) Copy of undertakings?:", content)
    if not heading or not match or match[1] not in MONTHS or not block.rstrip().endswith(("</ul>", "</a></p>")):
        raise ValueError("unrecognised undertaking heading, date, summary or document list")
    month = date(int(match[2]), MONTHS.index(match[1]) + 1, 1)
    if not date(year, 7, 1) <= month < date(year + 1, 7, 1) or month > updated:
        raise ValueError("undertaking month conflicts with page dates")
    links = re.findall(r'<a\b[^>]*\bhref="([^"]+)"[^>]*>', block)
    if (len(links) != block.count("<a ") or len(links) != block.count("</a>")
            or block.count("<ul>") != block.count("</ul>")):
        raise ValueError("incomplete links")
    files, releases = [], []
    for link in links:
        path = link.removeprefix(SITE)
        if re.fullmatch(r"/sites/default/files/[\w%./-]+\.(?:docx|xlsx|pdf)", path):
            files.append(SITE + path)
        elif re.fullmatch(r"/newsroom/media-releases/[\w%./-]+", path):
            releases.append(SITE + path)
        else:
            raise ValueError("unexpected link or pagination")
    if not any(f.endswith(".pdf") for f in files) or ("Copy of media release" in clean(block) and not releases):
        raise ValueError("missing undertaking or release")
    return dict(employer_heading=heading, undertaking_month=month.isoformat()[:7],
                summary=match[3], documents=files, media_releases=releases)


def parse(text, year, today):
    title = f"{year} to {year+1} enforceable undertakings"
    if (not text.rstrip().endswith("</html>") or f'<h1 class="page-title">{title}</h1>' not in text
            or re.search(r'rel="next"|[?&]page=|class="pager\b', text)):
        raise ValueError("unexpected annual page, pagination or incomplete response")
    empty_page.no_next_page(text)
    stamp, = re.findall(r"Content last updated:\s*(\d{4}-\d{2}-\d{2})<br", text)
    updated = date.fromisoformat(stamp)
    if updated > today:
        raise ValueError("future page date")
    article, = re.findall(r'<article class="node node--type-basic-page node--view-mode-full">(.*?)</article>', text, re.S)
    intro, *parts = re.split(r"<h2>(.*?)</h2>", article, flags=re.S)
    if (not parts or len(parts) != article.count("<h2") * 2 or len(parts) != article.count("</h2>") * 2
            or len(parts) != clean(article).count("Date of undertaking:") * 2
            or "<a " in intro or "<h3" in article):
        raise ValueError("missing or changed undertaking sections")
    body, = re.findall(r"^(.*)</div>\s*</div>\s*$", parts[-1], re.S)
    parts[-1] = body
    rows = [record(name, block, year, updated) for name, block in zip(parts[::2], parts[1::2])]
    if len({tuple(row["documents"]) for row in rows}) != len(rows):
        raise ValueError("duplicate document sections")
    return title, stamp, rows


def run(argv):
    url = ROOT
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--year", required=True, type=int, help="Financial year starting in July, from 2022")
        parser.add_argument("--name", help="Case-insensitive substring in employer heading")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        if not 2022 <= args.year <= today.year - (today.month < 7):
            raise InvalidInput("Use the July start year of a financial year from 2022 through the current one")
        query = plain(args.name)
        if args.name is not None and not query:
            raise InvalidInput("Supply a non-empty employer name")
        url += f"/{args.year}-{args.year+1}-enforceable-undertakings"
        text = nzfetch.fetch_text(url, allowed_hosts={"www.fairwork.gov.au"}, timeout=20, max_bytes=1500000, same_page=True)
        title, stamp, rows = parse(text, args.year, today)
        selected = [r for r in rows if query in plain(r["employer_heading"])]
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(title=title, annual_entries=len(rows), total=len(selected), returned=len(selected),
                    paging_finished=True, warning=NOTE)
        if not selected:
            return error_envelope(2, "No matching heading for this year. Other entries or years may apply.", meta)
        return result_envelope(selected, meta)
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify annual undertaking list. {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(meta["title"], meta["source_url"])
        print(LICENCE)
        print(meta["total"], "matches from", meta["annual_entries"], "entries · full page")
        print("Updated", meta["latest_data"], "retrieved", meta["retrieved_at"])
        print(NOTE)
        for row in data["results"]:
            print(row["undertaking_month"], row["employer_heading"])
            print(row["summary"])
            for link in row["documents"] + row["media_releases"]:
                print(link)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
