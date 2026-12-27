#!/usr/bin/env python3
"""Read one financial year of Fair Work Ombudsman litigation outcomes."""
import argparse
import unicodedata
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch

OWNER = "Fair Work Ombudsman"
SITE = "https://www.fairwork.gov.au"
ROOT = SITE + "/about-us/compliance-and-enforcement/litigation"
LICENCE = ("© Fair Work Ombudsman www.fairwork.gov.au · Attribution-NonCommercial 4.0 International "
           "https://creativecommons.org/licenses/by-nc/4.0/legalcode.en · Extracted, reformatted "
           "and optionally filtered. Exclusions apply. https://www.fairwork.gov.au/website-information/copyright")
NOTE = ("Published outcomes only. Joint headings can cover several parties. Keep the penalty wording with the whole case. "
        "Amounts are AUD. Later decisions and current compliance are unknown.")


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
    spaced = re.sub(r"</(?:p|li|div)>|<br\s*/?>", " ", text)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", spaced)).split())


def record(heading, block, year, updated):
    title = clean(heading)
    labels = re.split(r"<strong>(.*?)</strong>", block, flags=re.S)
    if (not title or clean(labels[0]) or [clean(s).casefold() for s in labels[1::2]] != [
            "date:", "nature of proceedings:", "penalty:", "decision:"]
            or block.count("<p") != block.count("</p>") or block.count("<a ") != block.count("</a>")
            or re.search(r"<(?:strike|del|s)\b|line-through", block, re.I)):
        raise ValueError("unverified headings or labels")
    stamp, nature, penalty, decision = (clean(t) or None for t in labels[2::2])
    day = datetime.strptime(stamp or "", "%d %B %Y").date()
    if not date(year, 7, 1) <= day < date(year+1, 7, 1) or day > updated:
        raise ValueError("inconsistent case date")
    links = [html.unescape(l) for l in re.findall(r'<a\b[^>]*href="([^"]+)"', labels[-1])]
    for link in links:
        source = urlsplit(link)
        if source.scheme not in ("http", "https") or source.netloc not in ("www.austlii.edu.au", "www8.austlii.edu.au"):
            raise ValueError("unexpected decision destination")
    warnings = []
    if len(links) != block.count("<a "):
        warnings.append("At least one decision link is missing or malformed. Check the original citation.")
    if not nature:
        warnings.append("Nature of proceedings is blank on source.")
    if not penalty or not re.search(r"\$\s*\d", penalty):
        warnings.append("No dollar figure in the penalty field. Amount unknown. Keep the wording as labelled.")
    if not decision:
        warnings.append("No decision text provided.")
    return dict(heading=title, listed_date=day.isoformat(), nature_of_proceedings=nature,
                penalty_text=penalty, decision=decision, decision_links=links, warnings=warnings)


def parse(text, year, today):
    title = f"{year} to {year+1} litigation outcomes"
    if (not text.rstrip().endswith("</html>") or f'<h1 class="page-title">{title}</h1>' not in text
            or re.search(r'rel="next"|[?&]page=|class="pager\b', text)):
        raise ValueError("unexpected annual page, pagination or incomplete response")
    # Keep the original citation for record() to flag a missing closing quote.
    checked = re.sub(r'(<strong>Decision:</strong>\s*<a [^<>]*?href=")[^"<>]*(?=>)',
                     r'\1"', text)
    empty_page.whole_list(checked)
    stamp, = re.findall(r"Content last updated:\s*(\d{4}-\d{2}-\d{2})<br", text)
    updated = date.fromisoformat(stamp)
    if not date(year, 7, 1) <= updated <= today:
        raise ValueError("page date outside expected range")
    warning = NOTE
    if today < date(year+1, 7, 1) and (today - updated).days > 150:
        warning += " The current financial year page is over 150 days old."
    article, = re.findall(r'<article class="node node--type-basic-page node--view-mode-full">(.*?)</article>', text, re.S)
    sections = re.split(r"<h2\b[^>]*>.*?</h2>", article, flags=re.S)
    records, skipped = [], []
    for section in sections:
        intro, *parts = re.split(r"<h3>(.*?)</h3>", section, flags=re.S)
        if (len(parts) != section.count("<h3") * 2 or len(parts) != section.count("</h3>") * 2
                or re.search(r"Nature of proceedings:|Penalty:|Decision:|Date:", clean(intro), re.I)):
            raise ValueError("changed outcome boundaries")
        for heading, block in zip(parts[::2], parts[1::2]):
            try:
                records.append(record(heading, block, year, updated))
            except ValueError:
                skipped.append(clean(heading) or f"Entry {len(records)+len(skipped)+1}")
    if not records or len(records) + len(skipped) != article.count("<h3"):
        raise ValueError("empty or incomplete annual outcomes")
    return records, dict(title=title, latest_data=stamp, annual_entries=len(records)+len(skipped),
                         skipped_headings=skipped, skipped_count=len(skipped), partial=bool(skipped),
                         paging_finished=True, warning=warning)


def run(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", type=int, required=True, help="July start year, 2022 onwards")
    parser.add_argument("--search", help="substring of a party heading, proceedings or decision text")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        today = today or datetime.now(ZoneInfo("Australia/Sydney")).date()
        if not 2022 <= args.year <= today.year - int(today.month < 7):
            raise InvalidInput("Use the July start year from 2022 through the current financial year")
        query = plain(args.search)
        if args.search is not None and not query:
            raise InvalidInput("Supply nonblank search text")
        url += f"/{args.year}-{args.year+1}-litigation-outcomes"
        text = nzfetch.fetch_text(url, allowed_hosts={"www.fairwork.gov.au"}, timeout=20, max_bytes=1500000, same_page=True)
        rows, info = parse(text, args.year, today)
        selected = [r for r in rows if any(query in plain((r[k] or ""))
                    for k in ("heading", "nature_of_proceedings", "decision"))]
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(info, total=len(selected), returned=len(selected))
        if not selected:
            if info["partial"]:
                return error_envelope(6, "No verified match in incomplete outcomes", meta)
            return error_envelope(2, "No match in this annual page. Other entries or years may apply.", meta)
        return result_envelope(selected, meta)
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Australia/Sydney time zone"
    except nzfetch.UnexpectedReply as exc:
        code, message = 6, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify litigation list: {exc}"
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
        print("{total} matches from {annual_entries} entries | single page | updated {latest_data} | "
              "retrieved {retrieved_at}".format(**meta))
        print(meta["warning"])
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped_headings"])
        for r in data["results"]:
            print("\n", r["listed_date"], r["heading"])
            print("Nature of proceedings", r["nature_of_proceedings"] or "unknown")
            print("Penalty", r["penalty_text"] or "unknown")
            print("Decision", r["decision"] or "unknown")
            for line in r["warnings"] + r["decision_links"]:
                print(line)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
