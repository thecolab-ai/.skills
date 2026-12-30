#!/usr/bin/env python3
"""Read one NZ council's published SmartyGrants round list."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit, quote

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCES = {
    "hamilton": ("Hamilton City Council", "https://hamilton.smartygrants.com.au/"),
    "napier": ("Napier City Council", "https://napier.smartygrants.com.au/"),
    "nelson": ("Nelson City Council", "https://ncc.smartygrants.com.au/"),
    "palmerston-north": ("Palmerston North City Council", "https://pncc.smartygrants.com.au/"),
    "queenstown-lakes": ("Queenstown Lakes District Council", "https://qldc.smartygrants.com.au/"),
    "tauranga": ("Tauranga City Council", "https://tauranga.smartygrants.com.au/"),
}
NOTE = ("Portal listings include enquiries and other forms. Individual eligibility, live availability "
        "and index update time unknown. A missing deadline means unknown. Other funds may exist.")
CARD = re.compile(
    r'<div class="chooseform">\s*<h3><a href="([^"]+)"(?: aria-labelledby="sgUpcomingRounds")?>'
    r'([^<>]+)</a></h3>\s*<div class="sg-indent">\s*<div>([^<>]+)</div>\s*'
    r'(?:<div>Submissions close ([^<>]+)\.</div>\s*)?'
    r'<div><a href="([^"]+)">Find out more about ([^<>]+)\.\.\.</a></div>\s*</div>\s*</div>'
)
HEADER = re.compile(r'<h2 id="sg(Current|Upcoming)Rounds">([^<]+)</h2>')


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(ok):
    if not ok:
        raise ValueError("Invalid portal")


def clean(value):
    return " ".join(html.unescape(value).split())


def local_time(value, opening):
    # Compare against a local wall clock, preserving the portal's wording in output.
    match = re.fullmatch(r"(.+?) (\d{1,2} [A-Za-z]+ \d{4}) \((NZDT|NZST)\)", value)
    require(match)
    clock, day, zone = match.groups()
    if clock == ("midnight (start of day)" if opening else "midnight (end of day)"):
        stamp = datetime.strptime(day, "%d %B %Y") + timedelta(days=int(not opening))
    else:
        stamp = datetime.strptime(f"{day} {clock}", "%d %B %Y %I:%M%p")
    require(stamp.replace(tzinfo=NZ).tzname() == zone)
    return stamp


def parse_card(card, stage, url, now):
    path, title, first, close, more, label = card.groups()
    title, first = clean(title), clean(first)
    require(title and "\ufffd" not in title and title == clean(label) and path == more and re.fullmatch(r"/[\w-]+", path))
    opening = None
    if stage == "Current":
        require(first == "Submissions are now open.")
    else:
        prefix = f"Submissions for the {title} will open at "
        require(first.startswith(prefix) and first.endswith("."))
        opening = first[len(prefix):-1]
        start = local_time(opening, True)
    if close:
        close = clean(close)
        end = local_time(close, False)
        require(not opening or end > start)
    return dict(title=title, listed_under=stage + " Rounds", opening=opening,
                opening_statement=first, closing=close, url=url.rstrip("/") + quote(path))


# Separate the record boundary from the stricter fields inside it.
RECORD = re.compile(r'<div class="chooseform">(?:(?!<div class="chooseform">).)*?</div>\s*</div>\s*</div>', re.S)


def parse(page, council, now, skipped=None):
    if skipped is None:
        skipped = []
    owner, url = SOURCES[council]
    require(page.rstrip().endswith("</html>"))
    page = re.sub(r"<!--.*?-->|<script\b.*?</script>", "", page, flags=re.S)
    title = {"hamilton": owner + " New Zealand", "palmerston-north": "Community Funding"}.get(council, owner)
    _, body = page.split(f"<h1>{title}</h1>")
    require(owner in page and "</main>" in body)
    body = body.split("</main>")[0]
    require(not re.search("unavailable|unable to load|error loading|under maintenance|service outage", clean(body), re.I))
    require(not re.search(r"""rel\s*=\s*['"]?next|paginat|load more|next page|[?&]page=""", body, re.I))
    notice = f"There are no rounds available for {owner} at the moment."
    if "<h2>Rounds</h2>" in body:
        require(body.count("<h2>Rounds</h2>") == 1 and body.count(notice) == 1)
        require(body.split("<h2>Rounds</h2>")[1].strip() == f"<p>{notice}</p>")
        require(not re.search(r"chooseform|sg(?:Current|Upcoming)Rounds|Submissions |error loading", body, re.I))
        require(not re.search(r"<a\b[^>]*>\s*Find out more about ", body, re.I))
        return [{"notice": notice, "rounds": []}]
    sections = HEADER.split(body)
    require(len(sections) in (4, 7) and notice not in body)
    require(not re.search(r"<a\b[^>]*>\s*Find out more about ", sections[0], re.I))
    results, links = [], Counter()
    for i in range(1, len(sections), 3):
        stage, heading, content = sections[i:i + 3]
        require(heading == stage + " Rounds")
        if len(sections) == 7:
            require(stage == ("Current" if i == 1 else "Upcoming"))
        remainder = RECORD.sub("", content).strip()
        require(remainder in ("", '<div class="chooseformheader">', "</div>"))
        records = RECORD.findall(content)
        require(records)
        rows = []
        for number, record in enumerate(records, 1):
            try:
                card = CARD.fullmatch(record)
                require(card)
                row = parse_card(card, stage, url, now)
            except (ValueError, OverflowError):
                label = re.search(r"<h3><a [^>]+>([^<>]+)</a>", record)
                name = clean(label[1]) if label else ""
                skipped.append(f"{heading} / {name or 'listing ' + str(number)}")
                continue
            links[row["url"]] += 1
            rows.append(row)
        if rows:
            results.append(dict(notice=None, rounds=rows, section=heading))
    require(sum(links.values()) + len(skipped) == body.count('class="chooseform"'))
    # A shared destination cannot establish which listing's dates apply.
    for group in results:
        skipped.extend(f'{group["section"]} / {row["title"]}' for row in group["rounds"] if links[row["url"]] > 1)
        group["rounds"] = [row for row in group["rounds"] if links[row["url"]] == 1]
    results = [group for group in results if group["rounds"]]
    require(results)
    return results


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=500_000, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() != requested.netloc.lower()
            or landed.path.rstrip("/") != requested.path.rstrip("/") or requested.query != landed.query):
        raise ValueError("Redirect changed the requested page or filters")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES, type=lambda s: plain(s).replace(" ", "-"))
    parser.add_argument("--search", help="Phrase in the round title")
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["nelson"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        term = plain(args.search)
        if args.search is not None and not term:
            raise InputError("Enter a nonempty title phrase.")
        page = fetch_page(url)
        now = datetime.now(NZ).replace(tzinfo=None)
        skipped = []
        groups = parse(page, args.council, now, skipped)
        meta = provenance(url, owner, licence=f"© {owner} and respective rights holders. See SKILL.md.")
        total = sum(len(g["rounds"]) for g in groups) + len(skipped)
        meta.update(total=total, paging_complete=True, partial=bool(skipped), skipped=skipped,
                    skipped_count=len(skipped), timezone="Pacific/Auckland", note=NOTE)
        if args.council == "queenstown-lakes":
            intro = re.sub(r"<!--.*?-->|<script\b.*?</script>", "", page, flags=re.S).split("</main>")[0]
            windows = re.findall(r"<p>(QLDC funding rounds open for applications from [^<>]+ each year\.)\s*</p>", intro)
            if len(windows) == 1:
                meta["annual_window"] = clean(windows[0])
                meta["note"] += " General timing only. " + meta["annual_window"]
        if term and total:
            groups = [{**g, "rounds": [r for r in g["rounds"] if term in plain(r["title"])]} for g in groups]
            groups = [g for g in groups if g["rounds"]]
            if not groups:
                if skipped:
                    raise ValueError("Unreadable titles may match")
                raise InputError("No matching title on this index. Try omitting --search.")
        meta["returned"] = sum(len(g["rounds"]) for g in groups)
        passed = [r["title"] for group in groups for r in group["rounds"]
                  if (r["opening"] and local_time(r["opening"], True) <= now)
                  or (r["closing"] and local_time(r["closing"], False) <= now)]
        if passed:
            meta["note"] += " Listed opening or closing has passed. Verify status for " + ", ".join(passed)
        if not meta["total"]:
            meta["note"] += " " + groups[0]["notice"] + " Other funding unknown."
            return result_envelope([], meta)
        return result_envelope(groups, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except (ValueError, OverflowError):
        return error_envelope(6, "Missing or changed funding round list. Dates unknown.", provenance(url, owner))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(meta["licence"], meta["returned"], "of", meta["total"], "listings · Pacific/Auckland")
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        print(meta["note"])
        for group in data["results"]:
            print(group["notice"] or group["section"])
            for row in group["rounds"]:
                print(row["title"], "|", row["opening_statement"], "| closes", row["closing"] or "unknown")
                print(row["url"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
