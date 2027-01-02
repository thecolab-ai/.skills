#!/usr/bin/env python3
"""Read StudyLink news lists and holiday notices, and give printed dates their year."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from html import unescape

import studylink
from studylink import SourceError, clean, plain

NEWS = "/about-studylink/news/"
HOLIDAYS = {
    "christmas": r"christmas|new year", "waitangi": r"waitangi", "easter": r"easter", "anzac": r"anzac",
    "kings-birthday": r"king'?s birthday", "matariki": r"matariki", "labour": r"labour",
    "other": r"(?:payments?|pay dates).*(?:closures?|closed|office hours)|anniversary|public holiday",
}
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
          "december"]
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTH = "(?:" + "|".join(MONTHS) + ")"
DATE = rf"(?:(?:{'|'.join(DAYS)}),? )?\d{{1,2}} {MONTH}(?: \d{{4}})?"
RANGE = re.compile(rf"\d{{1,2}}(?: {MONTH})? ?- ?\d{{1,2}} {MONTH}", re.I)
OPEN = re.compile(r"\b(?:re-?)?open(?:s|ed)?\b|\bre-?opening\b")
SPAN = re.compile(rf"{DATE} ?(?:-|to|until|till|through) ?(?:and including )?{DATE}|\b(?:until|till|from) (?:and including )?{DATE}")
CLOCK = r"(?:\d{1,2}(?:[:.]\d{2})? ?[ap]m|midday|noon|midnight)"
MOVED = [
    rf"normally paid on ({DATE}),? you'll be paid (?:early )?on ({DATE})",
    rf"payment is due on ({DATE}),? you'll be paid (?:early )?on ({DATE})",
    rf"payment for ({DATE}) will be available from ({DATE})",
]
UNCHANGED = re.compile(r"no (?:other )?changes? to pay|payments? .*will not change|still be paid on your normal pay day")


def holidays_in(title: str) -> list[str]:
    named = [name for name, words in HOLIDAYS.items() if re.search(words, plain(title))]
    return [n for n in named if n != "other"] or named


def listing(page) -> tuple[list[dict], int, list[int]]:
    """The notices on a news page, how many could not be read, and the archive years it links to."""
    main = page.markup[page.markup.index("<main"):page.markup.index("</main>")]
    found, bad = [], 0
    for chunk in re.split(r'<div class="listing[^"]*">', main)[1:]:
        link = re.search(r'<a\s[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', chunk, re.S)
        printed = re.search(r'class="date"[^>]*>(.*?)<', chunk, re.S)
        published = studylink._printed_date(clean(unescape(printed[1]))) if printed else None
        title = re.sub(r'<span id="top-story">.*?</span>', "", link[2], flags=re.S) if link else ""
        title = clean(unescape(re.sub(r"<[^>]+>", " ", title)))
        if not link or not title or not published:
            bad += 1
            continue
        path = unescape(link[1]).removeprefix(studylink.BASE)
        found.append({"title": title, "published": published, "holidays": holidays_in(title),
                      "url": studylink.BASE + path if path.startswith("/") else path})
    if not found:
        raise SourceError(6, f"{page.url} no longer lists news in the way this skill reads")
    years = sorted({int(y) for y in re.findall(rf'href="{NEWS}index-(20\d\d)\.html"', main)}, reverse=True)
    return found, bad, years


class Dates:
    """Turns dates printed in a notice into calendar dates, using its publication date and any printed weekday."""

    def __init__(self, published: date):
        self.published = published
        self.problems: list[str] = []
        self.seen: list[date] = []

    def read(self, printed: str) -> str | None:
        match = re.fullmatch(rf"(?:({'|'.join(DAYS)}),? )?(\d{{1,2}}) ({MONTH})(?: (\d{{4}}))?", plain(printed))
        if not match:
            self.problems.append(f"'{printed}' is not a date this skill can read")
            return None
        weekday, day, month, year = match[1], int(match[2]), MONTHS.index(match[3]) + 1, match[4]
        options = []
        for candidate in [int(year)] if year else [self.published.year + step for step in (-1, 0, 1)]:
            try:
                options.append(date(candidate, month, day))
            except ValueError:
                continue
        if weekday:
            options = [d for d in options if DAYS[d.weekday()] == weekday]
        if not year:  # notices come out shortly before the dates they give
            options = [d for d in options if -60 <= (d - self.published).days <= 300]
        if not options:
            self.problems.append(f"'{printed}' does not fit the calendar around {self.published.isoformat()}")
            return None
        best = min(options, key=lambda d: abs(d - self.published))
        self.seen.append(best)
        return best.isoformat()

    def item(self, printed: str) -> dict:
        printed = clean(printed)
        return {"printed": printed, "date": self.read(printed)}


def dates_in(line: str) -> list[str]:
    """Every single date in a line. Spans such as 21-28 December are left as text."""
    text = clean(line).replace("\u2013", "-")
    return re.findall(DATE, RANGE.sub("", text), re.I)


def clock(printed: str) -> str:
    text = plain(printed).replace(" ", "")
    if text in ("midday", "noon"):
        return "12:00"
    if text == "midnight":
        return "24:00"
    hour, minute = re.fullmatch(r"(\d{1,2})(?:[:.](\d{2}))?[ap]m", text).groups()
    return f"{int(hour) % 12 + (12 if text.endswith('pm') else 0):02d}:{minute or '00'}"


def payment_rows(section, dates: Dates, problems: list[str]) -> list[dict]:
    rows = []
    week = next((p for p in section["path"] if plain(p).startswith("week ")), None)
    for table in section["tables"]:
        heads = [plain(cell) for cell in table[0]]
        if len(heads) != 2 or "normally get paid on" not in heads[0] or "be paid on" not in heads[1]:
            problems.append(f"a payment table has new column headings: {' | '.join(table[0])}")
            continue
        for row in table[1:]:
            if len(row) != 2 or not row[0] or not row[1]:
                problems.append(f"unreadable payment row '{' | '.join(row)}'")
                continue
            normal = dates.item(row[0])
            same = bool(re.fullmatch(r"no changes?\.?", plain(row[1])))
            paid = {"printed": row[1], "date": normal["date"]} if same else dates.item(row[1])
            # Without both dates it is not known whether the pay day moves.
            changed = False if same else paid["date"] != normal["date"] if paid["date"] and normal["date"] else None
            rows.append({"week": week, "normal_pay_day": normal, "paid_on": paid, "changed": changed})
    for line in section["lines"]:
        text = clean(line).replace("\u2019", "'")
        for wording in MOVED:
            for normal, paid in re.findall(wording, text, re.I):
                rows.append({"week": week, "normal_pay_day": dates.item(normal), "paid_on": dates.item(paid),
                             "changed": True})
    return rows


def declarations(section, dates: Dates) -> list[dict]:
    found, now = [], studylink.nztime.now()
    for line in section["lines"]:
        text = clean(line).replace("\u2019", "'").removeprefix("- ")
        for match in re.finditer(rf"before ({CLOCK}) on ({DATE})", text, re.I):
            before = text[:match.start()]
            who = (re.search(r"^for (.+?),? declare", before, re.I)
                   or re.search(r"\bif (?:you're |your )(paid early on .+?|(?:official|normal) pay day is .+?),", before, re.I))
            day = dates.item(match[2])
            at = None
            if day["date"]:
                hours, minutes = map(int, clock(match[1]).split(":"))
                when = datetime.combine(date.fromisoformat(day["date"]) + timedelta(days=hours // 24), datetime.min.time())
                at = when.replace(hour=hours % 24, minute=minutes, tzinfo=studylink.nztime.NZ)
            found.append({"applies_to": who[1] if who else None, "declare_before": at.isoformat() if at else None,
                          "passed": at <= now if at else None,
                          "printed": f"before {match[1]} on {day['printed']}", "wording": text})
    return found


def closures(section, dates: Dates, problems: list[str]) -> list[dict]:
    """Closed days. A line on opening again, or a span of days, is named instead of listed as closed days."""
    found, lead = [], section["path"][-1]
    for line in section["lines"]:
        text = plain(line)
        if not text.startswith("- "):
            lead = line
        is_open = OPEN.search(text) or (OPEN.search(plain(lead)) and "clos" not in plain(lead) and "clos" not in text)
        printed = dates_in(line)
        if RANGE.search(text) or printed and (is_open or SPAN.search(text)):
            problems.append(f"closure dates left as text: {line.strip(' -')}")
            continue
        found += [{**dates.item(one), "wording": line.strip(" -")} for one in printed]
    return found


def read_notice(page, listed: str | None = None) -> dict:
    """Payment dates, income declaration deadlines and closures of one holiday notice."""
    published = page.published or listed
    if not published:
        raise SourceError(6, f"{page.url} no longer shows its publication date, so its dates cannot be given a year")
    dates, problems = Dates(date.fromisoformat(published)), []
    notice = {"title": page.title, "holidays": holidays_in(page.title), "published": published,
              "source_url": page.url, "page_modified": page.modified, "about": [page.summary] if page.summary else [],
              "payment_dates": [], "payment_notes": [], "declare_income": [], "declare_notes": [], "closed": [],
              "other": []}
    seen = set()
    for section in page.sections:
        top = plain(section["path"][0]) if section["path"] else ""
        if not top:
            notice["about"] += section["lines"]
        elif "online services" in top:
            continue
        elif "payment" in top or "pay date" in top:
            seen.add("payment")
            notice["payment_dates"] += payment_rows(section, dates, problems)
            notice["payment_notes"] += section["lines"]
        elif "declar" in top:
            seen.add("declare")
            notice["declare_income"] += declarations(section, dates)
            notice["declare_notes"] += section["lines"]
        elif re.search(r"office|contact cent|operating hours|clos", top):
            seen.add("closed")
            notice["closed"] += closures(section, dates, problems)
        else:
            notice["other"].append({"section": " > ".join(section["path"]), "text": section["lines"]})
    settled = [line for line in notice["payment_notes"] if UNCHANGED.search(plain(line)) and "other" not in plain(line)]
    if not notice["payment_dates"] and not settled:
        problems.append("no payment dates could be read from this notice, open the page")
    placed = {row[side]["printed"] for row in notice["payment_dates"] for side in ("normal_pay_day", "paid_on")}
    problems += [f"payment dates left as text: {line}" for line in notice["payment_notes"]
                 if line not in settled and set(dates_in(line)) - placed]
    placed = {row["wording"] for row in notice["declare_income"]}
    problems += [f"declaration dates left as text: {line}" for line in notice["declare_notes"]
                 if dates_in(line) and clean(line).replace("\u2019", "'").removeprefix("- ") not in placed]
    if "declare" in seen and not notice["declare_income"]:
        problems.append("the section on declaring income gives no date this skill can read, see declare_notes")
    if not notice["closed"]:
        problems.append("no closure dates could be read from this notice, open the page")
    notes = []
    if "declare" not in seen:
        notes.append("This notice does not say when to declare income.")
    today = studylink.today()
    if dates.seen and max(dates.seen) < today:
        notes.append(f"Every date in this notice has passed (today is {today.isoformat()} in New Zealand).")
    notice["last_date"] = max(dates.seen).isoformat() if dates.seen else None
    notice["notes"] = notes
    notice["not_read"] = problems + dates.problems
    return notice
