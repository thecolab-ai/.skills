"""Turn the councils' result papers into contests. Works on rows of text whose columns are joined by ' | '."""
from __future__ import annotations

import html
import re
from datetime import datetime

from common import SourceChanged, fold

STATUS = ("elected", "excluded")
NUMBER = r"\d[\d,]*(?:\.\d*)?"
VACANT = re.compile(r"^(.*\S) \((\d+) vacanc(?:y|ies)\)$")


def amount(value: str) -> int | float:
    text = value.replace(",", "").rstrip(".")
    return int(text) if "." not in text else int(float(text)) if float(text).is_integer() else float(text)


def contest(name: str, **known) -> dict:
    return {"contest": name, "vacancies": None, "quota_first_count": None, "quota_last_count": None, "voting_documents": None,
            "informal_votes": None, "blank_votes": None, "unopposed": False, "candidates": []} | known


def candidate(name: str, affiliation: str | None, status: str) -> dict:
    return {"name": name, "affiliation": affiliation, "status": status, "first_count_votes": None,
            "decided_at_count": None, "votes_when_decided": None}


def poll(name: str) -> dict:
    return {"contest": name, "options": [], "informal_votes": None, "blank_votes": None}


def key(name: str) -> str:
    """The same contest is spelt with and without macrons, and with and without "Regional"."""
    return fold(name).replace("ā", "a").replace("ō", "o").replace("regional ", "")


def checked(found: dict) -> dict:
    """A contest whose winners do not fill its vacancies was misread or changed, so say so instead of guessing."""
    won = sum(c["status"] == "elected" for c in found["candidates"])
    if not won or found["vacancies"] is not None and won != found["vacancies"]:
        raise SourceChanged(f"{found['contest']} shows {won} elected for {found['vacancies']} vacancies")
    first = [c["first_count_votes"] for c in found["candidates"]]
    total = found["voting_documents"]
    if total and None not in first and sum(first) + found["informal_votes"] + found["blank_votes"] != total:
        raise SourceChanged(f"{found['contest']} first-count votes do not add up to its {total} voting documents")
    # A quota is the first-count votes shared by one more than the vacancies. It fails if two contests get mixed.
    quota = found["quota_first_count"]
    if quota and first and None not in first and abs(quota - sum(first) / (found["vacancies"] + 1)) > 1.01:
        raise SourceChanged(f"{found['contest']} first quota {quota} does not fit its {sum(first)} first-count votes")
    return found


def declaration(rows: list[str]) -> tuple[list[dict], list[dict], str]:
    """electionz.com papers: a declaration, then a page or more for each contest with every count."""
    contests: dict[str, dict] = {}
    polls, current, detail, question, signed = [], None, None, None, None
    text, table = "", None
    for position, row in enumerate(rows):
        cells = [c.strip() for c in row.split(" | ")]
        if VACANT.match(row):
            name, count = VACANT.match(row).groups()
            current, detail, question = contest(name, vacancies=int(count)), None, None
            contests[key(name)] = current
        elif position + 1 < len(rows) and rows[position + 1].startswith("Result type:"):
            if rows[position + 1] != "Result type: Final":
                raise SourceChanged("the count report is not final")
            if key(row) not in contests:
                raise SourceChanged(f"the count pages name a contest that is not in the declaration: {row}")
            detail, current, question, table = contests[key(row)], None, None, None
        elif re.search(r"\bPoll \| Votes Received$", row):
            question, current = poll(cells[0]), None
            polls.append(question)
        elif question and len(cells) == 2 and re.fullmatch(NUMBER, cells[1]):
            if cells[0].startswith(("INFORMAL", "BLANK")):
                question["informal_votes" if cells[0].startswith("INFORMAL") else "blank_votes"] = amount(cells[1])
            else:
                question["options"].append({"option": cells[0], "votes": amount(cells[1])})
        elif current and cells[-1] in STATUS and len(cells) in (2, 3):
            current["candidates"].append(candidate(cells[0], cells[1].strip("()") if len(cells) == 3 else None, cells[-1]))
        elif current:
            text = f"{row} {rows[position + 1] if position + 1 < len(rows) else ''}"
            alone = re.search(r"number of vacancies, (.+?) is elected unopposed", text)
            if alone and not current["candidates"]:
                current["candidates"].append(candidate(alone[1], None, "elected"))
                current["unopposed"] = True
            if "(final quota)" in row and (quota := re.search(rf"last iteration was ({NUMBER})\. There were", text)):
                current["quota_last_count"] = amount(quota[1])
            if "There were" in row and (votes := re.search(rf"There were ({NUMBER}) informal votes and ({NUMBER}) blank votes", text)):
                current["informal_votes"], current["blank_votes"] = amount(votes[1]), amount(votes[2])
        elif detail:
            if first := re.match(rf"Quota at first iteration: ({NUMBER})$", row):
                detail["quota_first_count"] = amount(first[1])
            elif row == "CANDIDATE | STATUS | ITER | VOTES | NTV | QUOTA | KEEP":
                table = "summary"
            elif row == "ITER | CANDIDATE | VOTES":
                table = "counts"
            elif table:
                who = next((c for c in detail["candidates"] if c["name"] == cells[0 if table == "summary" else min(1, len(cells) - 1)]), None)
                numbers = [amount(n) for n in re.findall(NUMBER, " ".join(cells[2:]))]
                if table == "summary" and who and len(numbers) == 5 and cells[1] == who["status"]:
                    who["decided_at_count"], who["votes_when_decided"] = numbers[0], numbers[1]
                elif table == "counts" and who and cells[0] == "1" and len(numbers) == 1:
                    who["first_count_votes"] = numbers[0]
        if signed is None and re.fullmatch(r"\d{1,2} [A-Z][a-z]+ \d{4}", row):
            signed = datetime.strptime(row, "%d %B %Y").date().isoformat()
    if not contests or not signed or "The final result for" not in " ".join(rows[:12]):
        raise SourceChanged("the declaration no longer has its contests, date or final-result wording")
    for item in contests.values():
        if not item["unopposed"] and any(p["first_count_votes"] is None or p["votes_when_decided"] is None
                                         for p in item["candidates"]):
            raise SourceChanged("incomplete candidate counts in the declaration")
    check_polls(polls)
    return [checked(c) for c in contests.values()], polls, signed


def check_polls(polls: list[dict]) -> None:
    for item in polls:
        if len(item["options"]) != 2 or item["blank_votes"] is None or item["informal_votes"] is None:
            raise SourceChanged("incomplete poll results")


def city_summary(rows: list[str]) -> tuple[list[dict], list[dict], str]:
    """Palmerston North's result summary. The columns moved between 2022 and 2025, so they are read from the headings."""
    top = dict(r.split(": | ", 1) for r in rows if ": | " in r)
    if top.get("Result Type") != "Final":
        raise SourceChanged("the results file no longer says it is final")
    made = datetime.strptime(top["Generated on"], "%A %d %B %Y %H:%M:%S").date().isoformat()
    contests, polls, current, columns = [], [], None, []
    fields = {"Number of vacancies": "vacancies", "Total Voting Documents": "voting_documents", "Blanks": "blank_votes",
              "Informals": "informal_votes", "First Iteration Quota": "quota_first_count", "Last Iteration Quota": "quota_last_count"}
    for row in rows:
        label, _, value = row.partition(": | ")
        cells = [c.strip() for c in row.split(" | ")]
        if label == "Issue":
            current = poll(value) if " Poll" in value else contest(value)
            (polls if " Poll" in value else contests).append(current)
        elif current is None:
            continue
        elif label in fields and "candidates" in current:
            current[fields[label]] = amount(value)
        elif cells[0] == "Candidate Voting ID":
            columns = cells
        elif "options" in current and re.fullmatch(r"\d{3}", cells[0]):
            votes = amount(cells[-1].split()[0])
            if cells[1] in ("Informal", "Blank"):
                current[f"{cells[1].lower()}_votes"] = votes
            else:
                current["options"].append({"option": cells[1], "votes": votes})
        elif re.fullmatch(r"\d{3}", cells[0]):
            place = next((i for i, c in enumerate(cells) if c in STATUS), None)
            if place is None or "Votes Received" not in columns or columns[2:4] != ["Affiliation", "Iteration"]:
                raise SourceChanged("the results table has new columns")
            # Blank cells leave no gap: affiliation is there if a word sits before the first number.
            listed = None if re.fullmatch(r"\d+", cells[2]) else cells[2]
            numbers = cells[3 if listed else 2:]
            person = candidate(cells[1], listed, cells[place])
            person["decided_at_count"] = amount(numbers[0])
            person["votes_when_decided"] = amount(numbers[columns.index("Votes Received") - 3])
            person["id"] = cells[0]
            current["candidates"].append(person)
    if not contests:
        raise SourceChanged("the results file has no contests")
    for item in contests:
        if any(item[field] is None for field in fields.values()):
            raise SourceChanged("incomplete city contest totals")
        checked(item)
    check_polls(polls)
    return contests, polls, made


def first_counts(rows: list[str]) -> dict[str, int | float]:
    """Votes by candidate number at count 1 of a Palmerston North iteration report."""
    if "Result Type: | Final" not in rows:
        raise SourceChanged("the iteration report does not say final")
    votes, count = {}, None
    for row in rows:
        cells = [c.strip() for c in row.split(" | ")]
        if cells[0] == "Number:":
            count = cells[1]
        elif count == "1" and re.fullmatch(r"\d{3}", cells[0]) and len(cells) >= 6:
            votes[cells[0]] = amount(cells[2])
    if not votes:
        raise SourceChanged("the iteration report has no first count")
    return votes


def clean(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<i\b[^>]*>.*?</i>", "", fragment, flags=re.S))).split())


def unopposed(text: str) -> dict:
    """The 2022 declaration leaves out Wairarapa, where only one person stood. The council's page has it."""
    found = re.search(r"(Wairarapa Constituency) \((\d) vacancy\) As the number of nominations did not exceed the number of "
                      r"vacancies, ([^.,]{3,60}?) is elected unopposed", clean(text))
    if not found:
        raise SourceChanged("the page no longer has the unopposed Wairarapa result")
    return contest(found[1], vacancies=int(found[2]), unopposed=True) | {"candidates": [candidate(found[3], None, "elected")]}


def by_election_page(text: str) -> list[dict]:
    """The 2026 Wairarapa page: one table of candidate, affiliation and status, with no votes."""
    table = re.search(r"<table.*?</table>", text, re.S)
    rows = [[clean(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)] for r in re.findall(r"<tr.*?</tr>", table[0], re.S)] if table else []
    if not rows or [c.casefold() for c in rows[0]] != ["candidate", "affiliation", "status"] or "The result is final" not in clean(text):
        raise SourceChanged("the by-election page has a new layout or is no longer final")
    if any(len(r) != 3 or r[2].casefold() not in STATUS for r in rows[1:]):
        raise SourceChanged("the by-election table has a row that could not be read")
    return [checked(contest("Wairarapa General Constituency", vacancies=1) |
                    {"candidates": [candidate(n, a or None, s.casefold()) for n, a, s in rows[1:]]})]
