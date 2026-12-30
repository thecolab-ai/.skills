#!/usr/bin/env python3
"""Find HRC Gateway rounds and check a round's important dates."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

HOST = "gateway.hrc.govt.nz"
BASE = "https://" + HOST
SOURCE = BASE + "/funding/funding-calendar"
ZONE = "Pacific/Auckland"
OWNER = "Health Research Council of New Zealand"
EOI, FULL, REBUT, CREATION = "Expressions of interest", "Full applications", "Rebuttals", "Application creation"
NOTE = ("Includes past dates. Round year can differ from deadline year. Times assumed Pacific/Auckland. "
        "Creation may close earlier than submission. No eligibility or open status check.")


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def normal(text):
    return plain(text)


def fetch_text(url, **kwargs):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **kwargs)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query):
        raise ValueError("Redirect changed the requested URL or filters")
    return body.decode("utf-8")


def fetch(url):
    page = fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=750_000)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ("</html>" not in page or (url != SOURCE and "\ufffd" in page)
            or re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=""", page, re.I)):
        raise ValueError("Incomplete or paged HRC document")
    return page


def stamp(value, fmt="%d %b, %Y %I%p"):
    when = datetime.strptime(value, fmt).replace(tzinfo=NZ)
    if not 6 <= when.hour <= 21:
        raise ValueError("Unexpected time of day")
    return when.isoformat(timespec="minutes")


def calendar(page):
    zone, = re.findall(r'<div id="funding-calendar-zone"[^>]*>(.*?)<a href="#" class="scrollup">', page, re.S)
    if zone.strip() == "</div>":
        if re.search(r"unavailable|unable to load|maintenance|fcHeading|dl-funding-calendar", page, re.I):
            raise ValueError("Unverified calendar")
        return {}, []
    # Separate rows before validating headings so one damaged heading does
    # not merge that row's dates into the previous round.
    prefix, *blocks = re.split(r'<div class="row(?: [^"]*)?">', zone)
    if not blocks:
        # Compact calendars put the heading and list directly in the zone.
        prefix, *blocks = re.split(r'(?=<div class="(?:[^"]* )?fcHeading">)', zone)
    if not blocks or "<dl" in prefix or "fcHeading" in prefix:
        raise ValueError("Missing or incomplete calendar")
    links = [re.findall(r'<a [^>]*href="(/funding/[\w-]+/([a-z0-9-]+))">([^<]+)</a>', block)
             for block in blocks]
    counts = Counter(slug for group in links for _, slug, _ in group)
    rounds, skipped = {}, []
    for position, (block, group) in enumerate(zip(blocks, links), 1):
        name = clean(block.split("</div>", 1)[0])
        slug = group[0][1] if len(group) == 1 else None
        try:
            if (not name or not slug or counts[slug] != 1 or block.count("<dl") != 1
                    or '\ufffd' in block or block.count('fcHeading">') != 1
                    or block.count("dl-funding-calendar") != 1 or block.count("</dl>") != 1):
                raise ValueError("Invalid or repeated calendar entry")
            path, _, title = group[0]
            if clean(title) != name:
                raise ValueError("Unexpected round heading")
            rounds[slug] = dict(round=name, slug=slug, url=BASE+path, stages=calendar_stages(block))
        except ValueError:
            skipped.append(dict(position=position, round=name or None, slug=slug))
    return rounds, skipped


def calendar_stages(block):
    stages = []
    for label, raw in re.findall(r"<dt>([^<]+)</dt><dd>(.*?)</dd>", block, re.S):
        dates, *results = clean(raw).split(" Results: ")
        start, end = map(stamp, dates.split(" to "))
        if len(results) != (0 if label == REBUT else 1):
            raise ValueError("Unexpected results field")
        result = stamp(results[0]) if results else None
        if end <= start or result and end > result:
            raise ValueError("Reversed application window")
        stages.append(dict(stage=label, opens=start, closes=end, results_at=result))
    labels = [r["stage"] for r in stages]
    if (labels not in ([FULL], [FULL, REBUT], [EOI, FULL], [EOI, FULL, REBUT])
            or len(labels) != block.count("<dt") or len(labels) != block.count("<dd")):
        raise ValueError("Unexpected stage list")
    if labels[-1] == REBUT:
        full, rebuttal = stages[-2:]
        if rebuttal["opens"] < full["closes"] or rebuttal["closes"] > full["results_at"]:
            raise ValueError("Rebuttals outside the full application review period")
    return stages


def details(page, row):
    title, = re.findall(r"<h3>(.*?)</h3>", page, re.S)
    panel, = re.findall(r'<h4 class="panel-title">Important dates</h4>(.*?)'
                        r'<h4 class="panel-title">Helpful links</h4>', page, re.S)
    creation = re.match(r"Application creation Open (.*?) Close (.*?) (?:Expressions of interest|Full applications) ",
                        clean(panel))
    if clean(title) != row["round"] or not creation:
        raise ValueError("Missing or wrong round details")
    start, end = [stamp(v, "%d %B %Y %I%p") for v in creation.groups()]
    if end <= start or end > row["stages"][0]["closes"]:
        raise ValueError("Inconsistent creation dates")
    stages = [dict(stage=CREATION, opens=start, closes=end, results_at=None), *row["stages"]]

    def formatted(value, date_only=False):
        dt = datetime.fromisoformat(value)
        label = f"{dt.day} {dt:%B %Y}"
        return label if date_only else label + " " + dt.strftime("%I%p").lower().lstrip("0")

    # The detail page puts full results after the rebuttal window and omits the result time.
    words = []
    for i, stage in enumerate(stages):
        name = stage["stage"]
        words.extend([name, "Open", formatted(stage["opens"])])
        if name == REBUT:
            words.append(name)
        words.extend(["Close", formatted(stage["closes"])])
        if name == EOI or i == len(stages)-1:
            result = stages[i-1]["results_at"] if name == REBUT else stage["results_at"]
            words.extend(["Results available", formatted(result, True)])
    if " ".join(words) != clean(panel):
        raise ValueError("Round and calendar dates disagree or layout changed")
    return stages


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="cmd", required=True, parser_class=Parser)
    for cmd in ("find", "dates"):
        p = sub.add_parser(cmd, allow_abbrev=False)
        if cmd == "find":
            p.add_argument("name", nargs="?", help="part of round name")
        else:
            p.add_argument("slug", help="exact round slug from find")
        p.add_argument("--json", action="store_true")

    def meta():
        return provenance(SOURCE, OWNER, licence="HRC copyright. Personal or in-house use.")

    try:
        args = parser.parse_args(argv)
        term = normal((args.name or "").strip()) if args.cmd == "find" else ""
        if ((args.cmd == "find" and args.name is not None and not term)
                or (args.cmd == "dates" and not re.fullmatch("[a-z0-9-]+", args.slug))):
            raise InputError("Supply a round name or valid slug")
        rounds, skipped = calendar(fetch(SOURCE))
        info = dict(meta(), listed=len(rounds) + len(skipped), paging_complete=not skipped,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        note = NOTE
        if not rounds and not skipped:
            return result_envelope([], dict(info, total=0, latest_data=None, timezone=ZONE,
                                            note="No rounds listed. Availability unknown. " + note))
        if args.cmd == "find":
            rows = [r for r in rounds.values() if term in normal(r["round"])]
            note += " Calendar stages only. Use dates for the application creation window."
        else:
            rows = [rounds[args.slug]] if args.slug in rounds else []
        if not rows:
            if skipped:
                return error_envelope(6, "Cannot verify round in an incomplete calendar", info)
            raise InputError("Title filter did not match the listed HRC calendar titles" if args.cmd == "find"
                             else "Unknown round. Check find for a slug.")
        if args.cmd == "dates":
            r = rows[0]
            rows = [dict(r, stages=details(fetch(r["url"]), r))]
        last = max(s["results_at"] or "" for r in rounds.values() for s in r["stages"])
        if last[:10] < datetime.now(NZ).date().isoformat():
            note += " No current or future result dates among verified rounds. Calendar may be stale."
        return result_envelope(rows, dict(info, total=len(rows),
                                          latest_data=None, timezone=ZONE, note=note))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Could not retrieve HRC dates: {exc}", meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify HRC funding dates: {exc}", meta())


def main(argv):
    data = lookup(argv)
    info = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
        return data.get("error", {}).get("code", 0)
    if info.get("partial"):
        stream = sys.stderr if "error" in data else sys.stdout
        print("Partial calendar, skipped", info["skipped_count"], "rounds", file=stream)
        for item in info["skipped"]:
            print(item["position"], item["round"] or item["slug"] or "unknown round", file=stream)
    if "error" in data:
        print(data["error"]["message"], SOURCE, file=sys.stderr)
    else:
        print(OWNER, f"{info['total']} of {info['listed']} rounds | calendar update unknown")
        print(info["note"])
        for row in data["results"]:
            print(row["round"], row["slug"], row["url"], sep=" | ")
            for stage in row.get("stages", []):
                print(" ", stage["stage"], stage["opens"], "to", stage["closes"],
                      "results " + stage["results_at"] if stage["results_at"] else "")
        print(SOURCE, "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
