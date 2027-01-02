"""The Public Service Census result files: which page each is on, what its columns mean, and one shape for them all."""
from __future__ import annotations

import csv
import html
import io
import re
from collections import defaultdict

from psc import Changed, number

ROOT = "https://www.publicservice.govt.nz/data/public-service-census/"
SYSTEM = "All - Public Service"
AGREE = "Agree or strongly agree"
SCALE = ["Very Dissatisfied or Dissatisfied", "Neither Satisfied or Dissatisfied", "Very Satisfied or Satisfied"]
WELL, INTEG, UNACC = "engagement-and-wellbeing/wellbeing-health-and-safety", "integrity/integrity-culture", "integrity/unacceptable-behaviour"
PROD, CAP, SKILL, MOVE = "delivery/productivity", "capability-mobility/maori-crown", "capability-mobility/skills-and-qualifications", "capability-mobility/mobility"
PAY = "engagement-and-wellbeing/satisfaction-with-pay"


def _statements(page, words, column, value):
    """Each row is a statement, and the number is the share who agreed."""
    return {"page": page, "question": column, "response": f"={AGREE}", "values": [value], "about": words}


def _options(page, words, question, column, value, base=None):
    """Each row is one answer to a question the file does not repeat."""
    return {"page": page, "question": f"={question}", "response": column, "values": [value], "about": words, "base": base}


def _both(page, words, response="Response", value="Proportion", question="Question"):
    return {"page": page, "question": question, "response": response, "values": [value], "about": words}


# Topic name as the site prints it: where it is and which columns hold what. "=" marks fixed text, not a column.
TOPICS = {
    "Workload": _both(WELL, "over or under capacity, overloaded", "Response_desc"),
    "Work stress": _both(WELL, "how often staff feel stressed", "Response_desc"),
    "Job satisfaction": {"page": WELL, "question": "Question", "values": SCALE, "about": "overall job satisfaction, happy at work"},
    "Engagement": _statements(WELL, "enthusiasm, recommending the organisation, accomplishment", "QuestionOption", AGREE),
    "Health and safety": _statements(WELL, "leaders' commitment, managers caring about wellbeing", "Statement", "Agreement"),
    "Work life balance": {"page": "engagement-and-wellbeing/balancing-life-and-work", "question": "=Satisfaction with work-life balance", "values": SCALE, "about": "balance of work and life"},
    "Pay satisfaction": _both(PAY, "satisfaction with pay and conditions", value="Result", question="Statement"),
    "Pay reflects performance": _both(PAY, "whether pay matches performance", value="Result", question="Statement"),
    "Principles – agency": _statements(INTEG, "political neutrality, free and frank advice, merit, stewardship", "STATEMENT", AGREE),
    "Integrity culture": _statements(INTEG, "speaking up about wrongdoing, ethical managers, trust", "QuestionOption", AGREE),
    "Respectful workplace": _statements(INTEG, "respect, belonging, being yourself at work", "QuestionOption", "Strongly Agree or Agree"),
    "Involved in providing ministerial advice": {"page": INTEG, "question": "=Involved in providing ministerial advice", "response": "Question", "values": ["Proportion"], "about": "staff who prepare advice to Ministers"},
    "Experienced bullying or harassment": _options(UNACC, "share bullied or harassed in the last 12 months", "Experienced bullying or harassment in the last 12 months in current workplace", "Experienced bullying or harassment in last 12 months", "Proportion"),
    "Type of bullying or harassment": _options(UNACC, "sexual and racial harassment, verbal abuse, exclusion", "Type of bullying or harassment experienced in the last 12 months (could choose several)", "Type", "Proportion"),
    "Source of bullying or harassment": _options(UNACC, "managers, colleagues, clients, public", "Who was responsible for the bullying or harassment (could choose several)", "Type", "Proportion"),
    "Bullying or harassment – reporting": _options(UNACC, "whether it was reported", "Did you report the bullying or harassment?", "Did you report the bullying or harassment?", "Proportion", "people who said they were bullied or harassed"),
    "Bullying or harassment – reporting reasons": _options(UNACC, "why it was not reported", "Why the bullying or harassment had not been reported (could choose several)", "Type", "Proportion", "people who had not reported it"),
    "Resolution of bullying or harassment": {"page": UNACC, "question": "Statement", "extra": "Experienced bullying or harassment", "values": SCALE, "about": "satisfaction with how it is resolved"},
    "Experienced unfair treatment": {"page": UNACC, "question": "=Treated unfairly because of a personal characteristic", "response": "=Yes", "values": ["Proportion"], "about": "discrimination"},
    "Reasons for unfair treatment": _options(UNACC, "discrimination by age, gender, ethnicity, disability", "Reasons for the unfair treatment (could choose several)", "Type", "Proportion"),
    "Bullying and discrimination by grouping": {"page": UNACC, "question": "Measure", "response": "=Yes", "values": ["Proportion"], "group": "Grouping", "about": "by gender, ethnicity, disability and role, whole Public Service"},
    "Delivering outcomes": _statements("delivery/value-for-taxpayers", "value for taxpayers, better outcomes", "Statement", "Agreement"),
    "Leadership support for productivity": _statements(PROD, "senior leaders, managing change, poor performance", "STATEMENT", "AGREEMENT"),
    "Teamwork": _statements(PROD, "team collaboration and clear objectives", "Statement", "Agreement"),
    "Team productivity": _both(PROD, "how successful and efficient teams say they are"),
    "Barriers to productivity agency": _both(PROD, "staffing, technology, approvals, communication"),
    "Barriers to productivity interagency": _both(PROD, "barriers when working with other agencies"),
    "Work cross agency": _both(PROD, "share working with other agencies"),
    "Innovation": _statements("delivery/innovation", "new ideas, learning from mistakes", "Statement", "Agreement"),
    "Use of technology": _both("delivery/innovation", "AI use, digital skills"),
    "Skills level": _options(SKILL, "whether skills match the job", "How skills match the work", "QUESTION", "Proportion"),
    "Highest qualification": _options(SKILL, "degrees, diplomas and certificates held", "Highest qualification", "HighestQual_desc", "freq"),
    "Languages": {"page": SKILL, "question": "=Can hold an everyday conversation in this language", "values": ["Māori", "Samoan", "Sign", "Other"], "about": "Māori, Samoan, sign and other languages spoken"},
    "Māori Crown capability": _statements(CAP, "Treaty responsibilities, engaging with Māori", "QuestionOption", "AgreedPC"),
    "Support for te reo Māori": _statements(CAP, "encouragement to use and learn te reo", "QuestionOption", "AgreedPC"),
    "Te reo Māori capability": _options(CAP, "how well staff speak te reo", "How well staff can speak te reo Māori", "Level of te reo spoken / frequency of conversations in te reo", "TeReoPC"),
    "Career development": _statements(MOVE, "learning and development opportunities", "QuestionOption", "response"),
    "Intention": _options(MOVE, "plans to leave or stay, applying for other jobs", "Work intentions over the next 12 months (could choose several)", "IntentToLeave_desc", "freq"),
    "Reasons for considering leaving": _options(MOVE, "pay, career, restructuring", "Reasons for considering leaving (could choose several)", "Reasons to consider leaving", "Proportion", "people who said they were considering leaving"),
}


def words(markup: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def files(page: str) -> dict[str, str]:
    """{name: path} of the CSV files a page links to. The site prints 'Workload (CSV, 27 KB)'."""
    found = {}
    for path, label in re.findall(r'<a\b[^>]*href="([^"?]+\.csv)(?:\?[^"]*)?"[^>]*>(.*?)</a>', page, re.S | re.I):
        found.setdefault(re.sub(r"\s*\(CSV.*$", "", words(label)), html.unescape(path))
    return found


def _tidy(value: str) -> str:
    # Six files lost their macrons before publication: "M?ori", "K?kiri".
    return re.sub(r"\bK\?kiri\b", "Kōkiri", re.sub(r"\bM\?ori\b", "Māori", " ".join(value.split())))


def results(body: bytes, topic: str) -> tuple[list[dict], list[dict]]:
    """(answers, unreadable rows) of one file, one answer to a row, whatever the file's own layout."""
    spec = TOPICS[topic]
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = body.decode("cp1252", "replace")
    lines = [line for line in csv.reader(io.StringIO(text)) if any(cell.strip() for cell in line)]
    head = [cell.strip().casefold() for cell in lines[0]] if lines else []
    who = spec.get("group") or "Agency"
    undated = spec.get("group") and "surveydate" not in head
    need = [who, *([] if undated else ["SurveyDate"]), *spec["values"], *(spec[k] for k in ("question", "response", "extra") if spec.get(k) and not spec[k].startswith("="))]
    missing = [name for name in need if name.casefold() not in head]
    if missing:
        raise Changed(f"the {topic} file no longer has the columns {', '.join(missing)}")
    at = {name: head.index(name.casefold()) for name in need}
    rows, skipped, seen = [], [], set()

    def cell(line, key):
        name = spec.get(key)
        return None if not name else name[1:] if name.startswith("=") else _tidy(line[at[name]])

    for number_of, line in enumerate(lines[1:], 2):
        if len(line) != len(head):
            skipped.append({"row": number_of, "reason": "wrong number of columns"})
            continue
        year = None if undated else line[at["SurveyDate"]].strip()
        name = _tidy(line[at[who]])
        if not name or (year is not None and not re.fullmatch(r"20\d\d", year)):
            skipped.append({"row": number_of, "reason": "no agency or survey year"})
            continue
        for column in spec["values"]:
            raw = line[at[column]].strip()
            try:
                share = number(raw) if raw else None
                if raw and (share is None or not 0 <= share <= 1):
                    raise ValueError
            except ValueError:
                skipped.append({"row": number_of, "agency": name, "reason": f"{column} is not a share between 0 and 1: {raw!r}"})
                continue
            row = {"year": int(year) if year else 2025, "group" if spec.get("group") else "agency": name, "question": cell(line, "question"),
                   **({"among": f"{spec['extra']}: {cell(line, 'extra')}"} if spec.get("extra") else {}),
                   "response": cell(line, "response") if spec.get("response") else column, "proportion": share, "percent": None if share is None else round(share * 100, 1)}
            same = tuple(row.values())
            if same not in seen:
                seen.add(same)
                rows.append(row)
    if not rows:
        raise Changed(f"the {topic} file has no results")
    _withhold(rows)
    return rows, skipped


def _withhold(rows: list[dict]) -> None:
    """Treat ambiguous zeros as missing.

    Some zeros may mask small counts: at small agencies the answers to "did you
    report it?" add to 0, not 1. A 0 is kept only where the answers to its question add to 1 without help.
    """
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row.get(key) for key in ("year", "agency", "group", "question", "among"))].append(row)
    whole = {key: abs(sum(row["proportion"] or 0 for row in some) - 1) < 0.002 for key, some in groups.items() if len(some) > 1}
    shares = 2 * sum(whole.values()) > len(whole)  # answers to this file's questions normally add to 1
    for key, some in groups.items():
        for row in some:
            if row["proportion"] is None:
                row["missing"] = "blank in the file"
            elif row["proportion"] == 0 and not (shares and whole.get(key)):
                row.update(proportion=None, percent=None, missing="the file shows 0, which may mean too few people to publish")
