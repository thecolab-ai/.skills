#!/usr/bin/env python3
"""Read posted BNZ Breakers fixtures and scores for personal use."""
import unicodedata
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SITE = "https://www.nzbreakers.basketball"
URL = SITE + "/schedule"
OWNER = "BNZ Breakers"
NOTE = ("Personal use only. Times as displayed, zone unstated. Update date, "
        "confirmation, final status and missing scores unknown. Only listed fixtures.")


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


def clean(text):
    return " ".join(html.unescape(text).split())


def card(block):
    if block.count("data-card-to-update") != 1:
        raise ValueError("Missing or repeated fixture marker")
    stage, = re.findall(r'<h3 fs-list-field="rounds">([^<]+)</h3>', block)
    (raw, path), = re.findall(r'data-date="([^"]+)" href="(/schedule/[a-z\d-]+)"', block)
    day = datetime.strptime(raw, "%B %d, %Y")
    home, away = map(clean, re.findall(r'<p fs-list-field="team"[^>]*>([^<]+)</p>', block))
    displayed, = re.findall(r'<p fs-list-field="date"[^>]*>([^<]+)</p>', block)
    time, = re.findall(r'<p fs-list-field="time"[^>]*>([^<]+)</p>', block)
    venue, = re.findall(r'<p fs-list-field="venue"[^>]*>([^<]+)</p>', block)
    if (day.strftime("%d %b %y") != clean(displayed) or not path.endswith(day.strftime("-men-%d-%m-%Y"))
            or not clean(venue) or not clean(stage) or not clean(home) or not clean(away)
            or (home, away).count(OWNER) != 1):
        raise ValueError("Inconsistent fixture date, teams or venue")
    datetime.strptime(time, "%I:%M %p")
    scores = re.findall(r'<h3 [^>]*data-element="(home|away)-score"[^>]*>([^<]*)</h3>', block)
    if [side for side, _ in scores] != ["home", "away"] or block.count('fs-list-field="score"') != 2:
        raise ValueError("Missing or reordered score fields")
    first, second = [clean(score) for _, score in scores]
    if (first or second) and not all(re.fullmatch(r"[0-9]{1,3}", score) for score in [first, second]):
        raise ValueError("Incomplete score pair")
    return dict(round=clean(stage), date=day.date().isoformat(), displayed_time=time, venue=clean(venue),
                home=home, away=away, home_score=int(first) if first else None,
                away_score=int(second) if second else None, url=SITE + path)


def fetch_page():
    raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=["www.nzbreakers.basketball"],
                                        timeout=14, max_bytes=850000, expect_json=False)
    if final.split("#", 1)[0].removesuffix("/") != URL.removesuffix("/"):
        raise ValueError("Source redirected to a different listing")
    return raw.decode("utf-8")


def parse(page):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if ("</html>" not in page or "Season Schedule" not in page or "\ufffd" in page
            or page.count('class="w-pagination-wrapper"></div>') != 1
            or re.search(r"""\srel\s*=\s*(?:["'][^"'<>]*\s|["']?)next(?=[\s"'/>])|w-pagination-next|[?&][\w-]*page=\d""", page, re.I)):
        raise ValueError("Incomplete or paged schedule")
    blocks = page.split('<div class="schedule-collection-item">')[1:]
    if (not blocks and re.search(
            r'<div fs-list-load="more" fs-list-element="list" role="list" class="list rows-1em w-dyn-items">\s*</div>'
            r'\s*<div class="w-pagination-wrapper"></div>', page)
            and not re.search(r"fs-list-field=|data-card-to-update|/schedule/[^\s'\"]+|unavailable|unable to load|maintenance|failed to load|access denied", page, re.I)):
        return [], []
    if (not blocks or len(blocks) < page.count('fs-list-field="date"')
            or len(blocks) < page.count("data-card-to-update")):
        raise ValueError("Missing or partial schedule cards")
    rows, skipped, seen = [], [], set()
    for i, block in enumerate(blocks, 1):
        links = set(re.findall(r'href="(/schedule/[a-z\d-]+)"', block))
        if seen.intersection(links):
            raise ValueError("Duplicate fixture")
        seen.update(links)
        try:
            rows.append(card(block))
        except ValueError:
            skipped.append(next(iter(links)) if len(links) == 1 else f"fixture {i}")
    if not rows:
        raise ValueError("No readable fixtures")
    return rows, skipped


def round_name(value):
    stage = plain(value)
    number = re.fullmatch(r"(?:(?:round|rd\.?|r) *)?0*([1-9][0-9]*)", stage)
    if number:
        return "round " + number[1]
    return "preseason" if stage == "pre season" else stage


def team_name(value):
    # The cards abbreviate South East, while the fixture links spell it out.
    # Keep punctuation in partial queries such as "E." significant.
    return re.sub(r"^(?:south east|s\.? ?e\.?)(?= |$)", "s.e.", plain(value))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--round", help="Round number, e.g. Rd 1, or stage, e.g. Blitz or Preseason")
    parser.add_argument("--opponent", help="Part of the opposing club's name")
    parser.add_argument("--venue", help="Part of the listed venue name")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.round is None and args.opponent is None and args.venue is None:
            raise Invalid("Choose a round, opponent or venue")
        stage = round_name(args.round)
        opponent = team_name(args.opponent)
        venue = plain(args.venue)
        if ((args.round is not None and not stage) or
                (args.venue is not None and not any(c.isalnum() for c in venue)) or
                (args.opponent is not None and not any(c.isalnum() for c in opponent))):
            raise Invalid("Enter nonblank filters")
        page = fetch_page()
        listed, skipped = parse(page)
        rows = [r for r in listed if (not stage or round_name(r["round"]) == stage)
                and venue in plain(r["venue"])
                and opponent in team_name(r["away"] if r["home"] == OWNER else r["home"])]
        warning = NOTE
        if skipped:
            warning += f" Skipped {len(skipped)} invalid fixtures ({', '.join(skipped)}). Dates cover readable cards only."
        if listed and not rows:
            if skipped:
                raise ValueError("Cannot verify requested fixtures. " + warning)
            raise Invalid("No matching round, opponent or venue in the published schedule")
        meta = provenance(url, OWNER, latest_data=max((r["date"] for r in rows), default=None))
        meta.update(listed=len(listed) + len(skipped), returned=len(rows), paging_complete=True, partial=True,
                    skipped=len(skipped), skipped_rows=skipped, warning=warning, time_zone=None, units="points",
                    schedule_through=max((r["date"] for r in listed), default=None))
        if not listed:
            meta["warning"] += " No fixtures listed. Game dates unknown."
        elif not skipped and meta["schedule_through"] < datetime.now(NZ).date().isoformat():
            meta["warning"] += " All dates have passed. Historical schedule only."
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify Breakers schedule: {exc}"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']} | {len(rows)}/{meta['listed']} | points")
        print(meta["warning"])
        for r in rows:
            score = "score unknown" if r["home_score"] is None else f'{r["home_score"]}–{r["away_score"]}'
            print(r["round"], r["date"], r["displayed_time"], r["venue"], r["home"], score, r["away"], r["url"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
