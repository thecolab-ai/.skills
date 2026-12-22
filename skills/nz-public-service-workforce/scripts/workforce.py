"""Read the Public Service Commission's workforce CSVs and match agency names in them.

Raises ValueError when a file no longer has the shape it expects.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from datetime import date, datetime

SMALL = set("of the and for in on te o a".split())
GENERIC = set("ministry department office agency".split())
TOTAL_GROUPS = "Total"


def decode(body: bytes) -> str:
    """Files in the same folder use different encodings."""
    try:
        return body.decode("utf-8-sig")
    except UnicodeDecodeError:
        return body.decode("cp1252")


def table(body: bytes, *columns: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(decode(body)))
    missing = [c for c in columns if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"a workforce file is missing columns: {', '.join(missing)}")
    rows = [{k: (v or "").strip() for k, v in row.items() if k} for row in reader]
    if not rows:
        raise ValueError("a workforce file has no rows")
    return rows


def number(text: str, what: str) -> float | None:
    if not text:
        return None
    try:
        value = float(text.replace(",", ""))
    except ValueError:
        raise ValueError(f"unexpected {what}: {text!r}") from None
    return int(value) if value.is_integer() else round(value, 4)


def slash_date(text: str) -> date:
    try:
        return datetime.strptime(text.split()[0], "%d/%m/%Y").date()
    except (ValueError, IndexError):
        raise ValueError(f"unexpected date: {text!r}") from None


# ---- agency names -------------------------------------------------------------------------


def words(name: str) -> list[str]:
    plain = "".join(c for c in unicodedata.normalize("NFKD", name.casefold()) if not unicodedata.combining(c))
    return re.findall(r"[\w?]+", re.sub(r"\bnz\b", "new zealand", plain.replace("'", "")))


def same(query: str, word: str) -> bool:
    """The source has '?' where a macron vowel was lost, so M?ori matches maori."""
    return len(query) == len(word) and all(a == b or (b == "?" and a in "aeiou") for a, b in zip(query, word))


def matches(query: str, name: str, acronym: str = "") -> bool:
    wanted, have = words(query), words(name)
    if len(wanted) == 1 and len(wanted[0]) >= 2:
        if acronym:
            if wanted[0] == acronym.casefold():
                return True
        elif len(wanted[0]) >= 3 and any(
                "".join(w[0] for w in have if full or w not in SMALL).startswith(wanted[0]) for full in (True, False)):
            return True
    core = [w for w in wanted if w not in SMALL]
    if acronym:  # the pay file shortens "Ministry of Education" to "Education"
        core = [w for w in core if w not in GENERIC or any(same(w, h) for h in have)]
    return bool(core) and all(any(same(w, h) for h in have) for w in core)


# ---- files --------------------------------------------------------------------------------


def headcount(body: bytes, name_column: str) -> tuple[list[dict], list[str]]:
    """FTEs at each published date, newest first, with changes worked out from those figures.

    The files' own percentage columns are not used: one file has '-3.82%' and the other -0.0382.
    """
    rows = table(body, name_column)
    dated = []
    for column in rows[0]:
        match = re.fullmatch(r"FTEs as at (\d{1,2} \w+ \d{4})", column)
        if match:
            dated.append((datetime.strptime(match[1], "%d %B %Y").date(), column))
    dated.sort(reverse=True)
    if len(dated) < 2:
        raise ValueError("the FTE file no longer has dated FTE columns")
    output = []
    for row in rows:
        if not row[name_column]:
            continue
        values = {day.isoformat(): number(row[column], "FTE value") for day, column in dated}
        changes = []  # each date against the one before it, so a 12-month change never mixes with a quarter's
        for (later, _), (earlier, _) in zip(dated, dated[1:]):
            after, before = values[later.isoformat()], values[earlier.isoformat()]
            if after is not None and before is not None:
                changes.append({"from": earlier.isoformat(), "to": later.isoformat(), "fte": round(after - before, 2),
                                "percent": round((after - before) / before * 100, 2) if before else None})
        output.append({"agency": row[name_column], "fte": values, "changes": changes})
    if not any(r["agency"].upper().startswith("TOTAL") for r in output):
        raise ValueError("the FTE file has no total row; it may be cut short")
    return output, [day.isoformat() for day, _ in dated]


def history(body: bytes) -> list[dict]:
    rows = [{"agency": r["Org Name"], "date": slash_date(r["SurveyDate"]).isoformat(), "fte": number(r["FTEs"], "FTE value")}
            for r in table(body, "FTEs", "Org Name", "SurveyDate")]
    return sorted(rows, key=lambda r: (r["agency"].casefold(), r["date"]))


def contractors(body: bytes) -> list[dict]:
    """Spend for each period. Every figure counts from 1 July, so September is 3 months and June is 12."""
    output, seen = [], set()
    for row in table(body, "PERIOD", "AGENCY", "TYPE", "OPEX", "CAPEX"):
        end = slash_date(row["PERIOD"])
        months = (end.month - 7) % 12 + 1
        if months % 3:
            raise ValueError(f"contractor spend has an unexpected period: {row['PERIOD']}")
        if (end, row["AGENCY"]) in seen or not row["AGENCY"]:
            raise ValueError(f"contractor spend repeats or omits an agency at {end}: {row['AGENCY']!r}")
        seen.add((end, row["AGENCY"]))
        output.append({"agency": row["AGENCY"], "group": row["TYPE"], "period_end": end.isoformat(),
                       "period_start": date(end.year - (end.month < 7), 7, 1).isoformat(), "months": months,
                       "opex_nzd": number(row["OPEX"], "spend"), "capex_nzd": number(row["CAPEX"], "spend")})
    return sorted(output, key=lambda r: (r["period_end"], r["agency"].casefold()))


PAY = {"Average Salary": "average_salary_nzd", "Gender Pay Gap": "gender_pay_gap_percent", "FTEs": "fte", "Headcount": "headcount",
       "Average Age": "average_age", "Percent Female": "women_percent"}
SHARES = {"Gender Pay Gap", "Percent Female", "Unplanned Turnover"}


def pay(body: bytes, kind: str) -> list[dict]:
    name, year = ("Org Name", "Year") if kind == "agency" else ("HRC Occupational Group", "SURVEY_YEAR")
    columns = {**PAY, "Unplanned Turnover": "unplanned_turnover_percent"}
    needed = [name, year, *columns, *(["Org Acronym", "SurveyDate"] if kind == "agency" else [])]
    output = []
    for row in table(body, *needed):
        if not re.fullmatch(r"20\d\d", row[year]):
            raise ValueError(f"unexpected survey year: {row[year]!r}")
        if kind == "agency" and row["SurveyDate"] != f"{row[year]}-06-30":
            raise ValueError(f"unexpected survey date: {row['SurveyDate']!r}")
        record = {kind: row[name], **({"acronym": row["Org Acronym"]} if kind == "agency" else {}), "as_at": f"{row[year]}-06-30"}
        for column, field in columns.items():
            value = number(row[column], column)
            record[field] = round(value * 100, 1) if value is not None and column in SHARES else round(value, 1) if value is not None else None
        output.append(record)
    return sorted(output, key=lambda r: (r["as_at"], r[kind].casefold()))
