#!/usr/bin/env python3
"""Read advertised 50 m lane periods and linked holiday hours for The Olympic."""
import argparse
from collections import Counter
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

# A rel attribute can contain several space-separated link types.
NEXT_PAGE = re.compile(r"""\srel\s*=\s*(?:["'][^"'<>]*\s|["']?)next(?=[\s"'/>])""", re.I)
OWNER = "The Olympic Pools and Fitness Centre"
BASE = "https://theolympic.co.nz/"
LANES = BASE + "lane-space-and-availability/"
HOURS = BASE + "holiday-hours/"
WARNING = ("Undated recurring schedule. Overlapping periods may disagree. Never combine counts. "
           "Check the stated season only. Holiday closures override lane periods. Facility hours do not confirm pool access. "
           "Pool use ends 15 minutes before closing. Live availability unknown.")


class Redirect(ValueError):
    pass


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=["theolympic.co.nz"], timeout=12, max_bytes=2_000_000)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise Redirect("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def fetch(url):
    page = fetch_text(url)
    if ("</html>" not in page or "\ufffd" in page or NEXT_PAGE.search(page)
            or re.search(r'>Load more<', page, re.I)):
        raise ValueError("Incomplete or paginated page")
    return re.sub(r"(?is)<(script|style)\b.*?</\1>", "", page)


def lines(page):
    return [" ".join(html.unescape(s).split()) for s in re.split("<[^>]+>", page) if s.strip()]


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


CLOCK = r"(?:0?[1-9]|1[0-2]):[0-5][0-9]"
DASH = r" *[-\u2010-\u2015\u2212] *"
RANGE = rf"{CLOCK}( [ap]m)?{DASH}{CLOCK} [ap]m"


def lane_cards(group):
    # The live layout puts each period in a separate cell.
    if "CELL" in group:
        if group[0] != "CELL":
            raise ValueError("Unexpected timetable text")
        starts = [i for i, value in enumerate(group) if value == "CELL"] + [len(group)]
        return [group[i+1:j] for i, j in zip(starts, starts[1:])]
    if len(group) % 6:
        raise ValueError("Incomplete lane timetable")
    return [group[i:i+6] for i in range(0, len(group), 6)]


def periods(page):
    items = lines(re.sub(r"<td\b[^>]*>", "<td>CELL<br>", page))
    if "final 15 minutes" not in " ".join(items) or "6 lanes" not in " ".join(items):
        raise ValueError("Pool terms changed")
    a = [plain(x) for x in items].index("monday friday.") + 1
    b = items.index("Weekends", a)
    c = items.index("Saturday & Sunday.", b) + 1
    d = items.index("Learners Pool", c)
    rows, skipped = [], []
    missing = []
    for section, group in (("Weekdays", items[a:b]), ("Weekends", items[c:d])):
        if not group:
            missing.append(section)
        for number, card in enumerate(lane_cards(group), 1):
            if len(card) != 6:
                skipped.append(f"{section} card {number} ({card[0] if card else 'unnamed'})")
                continue
            name, count, label, reserved, time, days = card
            if (label != "open lanes" or not re.fullmatch("[0-6]", count)
                    or not re.fullmatch("[0-6] reserved", reserved)
                    or int(count) + int(reserved[0]) != 6
                    or not re.fullmatch(RANGE, time.casefold())
                    or not days or not name):
                skipped.append(name or f"period {len(rows) + len(skipped) + 1}")
                continue
            rows.append(dict(period=name, open_lanes=int(count), reserved_lanes=int(reserved[0]),
                             local_time=time, day_label=days))
    counts = Counter(r["period"] for r in rows)
    skipped.extend(r["period"] for r in rows if counts[r["period"]] > 1)
    rows = [r for r in rows if counts[r["period"]] == 1]
    if not rows or len(rows) + len(skipped) < items.count("open lanes"):
        raise ValueError("Unexpected or duplicate lane periods")
    return rows, skipped, missing


def learners(page):
    items = lines(page)
    labels = [plain(x) for x in items]
    try:
        start = labels.index("weekdays · monday friday", labels.index("learners pool"))
        weekend = labels.index("weekends · saturday & sunday", start)
        end = labels.index("school holidays and busy periods", weekend)
    except ValueError:
        return None
    entries, skipped = [], []
    for first, last in ((start, weekend), (weekend, end)):
        group = items[first+1:last]
        if not group or len(group) % 2:
            skipped.append(items[first])
            continue
        for time, status in zip(group[::2], group[1::2]):
            if not ((plain(status) == "reserved lessons" and re.fullmatch(RANGE, time.casefold()))
                    or (plain(status) == "open for use" and re.fullmatch(
                        rf"all other times|{CLOCK} [ap]m onwards", plain(time)))):
                skipped.append(f"{items[first]} {time}")
                continue
            entries.append(dict(day_label=items[first], local_time=time, status=status))
    if not entries:
        return None
    return dict(entries=entries, skipped=skipped, skipped_count=len(skipped))


def holiday_highlights(page):
    highlights, skipped = [], []
    for section in page.split('<div class="olyhh-bar">')[1:]:
        # The bar wraps a series of separate date/notice pairs in an inner div.
        bar = re.match(r"\s*<div\b[^>]*>(.*?</div>)\s*</div>\s*</div>", section, re.S)
        if not bar:
            skipped.append("unrecognised holiday bar")
            continue
        cards = re.findall(r"<div\b[^>]*>(.*?)</div>", bar[1], re.S)
        if not cards:
            skipped.append("empty holiday bar")
        for number, card in enumerate(cards, 1):
            date = re.search(r"<strong>(.*?)</strong>", card, re.S)
            label = " ".join(lines(date[1])) if date else ""
            note = re.fullmatch(r"\s*<span>(.*?)</span>\s*", card[date.end():], re.S) if date else None
            notice = " ".join(lines(note[1])) if note else ""
            if label and notice:
                highlights.append(dict(day_label=label, notice=notice))
            else:
                skipped.append(label or f"highlight {number}")
    return highlights, skipped


def holiday(page):
    season, = [s for s in lines(page) if re.fullmatch(r"summer 20\d\d \d\d", plain(s))]
    tables = re.findall("<table>(.*?)</table>", page, re.S)
    if not tables or page.count("<table") != len(tables) or page.count("</table>") != len(tables):
        raise ValueError("Holiday timetable changed")
    highlights, skipped_highlights = holiday_highlights(page)
    rows, skipped = [], []
    for table in tables:
        entries = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
        if not entries or len(entries) != table.count("<tr") or len(entries) != table.count("</tr>"):
            raise ValueError("Partial holiday hours")
        recognised = False
        for entry in entries:
            match = re.fullmatch(r'<th scope="row">([^<]+)(?:<small>(.*?)</small>)?</th><td>(.*?)</td>', entry, re.S)
            if not match:
                labels = lines(entry)
                skipped.append(labels[0] if labels else f"holiday row {len(rows) + len(skipped) + 1}")
                continue
            recognised = True
            date, note, hours = match.groups("")
            day = " ".join(lines(date))
            time = " ".join(lines(hours))
            hour = r"(?:0?[1-9]|1[0-2])(?::[0-5][0-9])?[ap]m"
            if not day or not re.fullmatch(rf"{hour}{DASH}{hour}|closed|normal hours", time.casefold()):
                skipped.append(day or f"holiday row {len(rows) + len(skipped) + 1}")
                continue
            rows.append(dict(day_label=day, notice=" ".join(lines(note)) or None, facility_hours=time))
        if not recognised:
            raise ValueError("Holiday table layout changed")
    if not rows:
        raise ValueError("Missing holiday information")
    return dict(source_url=HOURS, season=season, entries=rows, total=len(rows), highlights=highlights,
                skipped_count=len(skipped), skipped=skipped, skipped_highlights=skipped_highlights)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    url = LANES
    try:
        parser.parse_args(argv)
        page = fetch(url)
        rows, skipped, missing = periods(page)
        meta = provenance(url, OWNER)
        extra = None
        if f'href="{HOURS}"' in page:
            url = HOURS
            try:
                extra = holiday(fetch(url))
                extra["retrieved_at"] = provenance(url, OWNER)["retrieved_at"]
            except nzfetch.FetchError as exc:
                if exc.status not in (404, 410) or exc.limited:
                    raise
            except Redirect:
                raise
            except ValueError:
                pass
        warning = WARNING if extra else f"Holiday hours and closures unknown. Check {HOURS} before using lane periods. " + WARNING
        learner = learners(page)
        if learner:
            warning += " School holidays and busy periods may change learner pool times."
            if learner["skipped"]:
                warning += f" Skipped {learner['skipped_count']} learner periods. " + ", ".join(learner["skipped"])
        else:
            warning += " Learner pool timetable unknown."
        if extra and extra["skipped"]:
            warning += f" Skipped {extra['skipped_count']} holiday rows. Closures unknown for " + ", ".join(extra["skipped"])
        if extra and extra["skipped_highlights"]:
            warning += " Skipped holiday highlights. Closures unknown for " + ", ".join(extra["skipped_highlights"])
        rule = "Outside reserved sessions, all 6 lanes are open to the public."
        meta.update(learners_pool=learner, outside_reservations=rule if rule in page and not (missing or skipped) else None)
        if missing:
            warning += f" No periods listed for {missing[0]}. Lane availability unknown."
        if skipped:
            warning += f" Skipped {len(skipped)} inconsistent periods. Lane counts unknown for " + ", ".join(skipped) + "."
        meta.update(skipped_count=len(skipped), skipped_periods=skipped,
                    weekly_periods=len(rows), holiday_schedule=extra, warning=warning, partial=True,
                    updated_at=None, time_zone="Pacific/Auckland", paging_complete=True)
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else "Missing or changed pool schedule"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{LANES} | retrieved {meta['retrieved_at']} | Auckland time")
        print(meta["warning"])
        if extra:
            print(extra["source_url"], extra["retrieved_at"], extra["season"], extra["total"], "entries")
            for h in extra["highlights"]:
                print(h["day_label"], h["notice"])
            for h in extra["entries"]:
                print(h["day_label"], h["notice"] or "", "facility hours", h["facility_hours"])
        if learner:
            for entry in learner["entries"]:
                print("Learners Pool", entry["day_label"], entry["local_time"], entry["status"], sep=" | ")
        if meta["outside_reservations"]:
            print(meta["outside_reservations"])
        print(len(rows), "recurring 50 m lane periods")
        for r in rows:
            print(r["period"], r["day_label"], r["local_time"], r["open_lanes"], "open",
                  r["reserved_lanes"], "reserved")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
