#!/usr/bin/env python3
"""Read the schedules of one tariff concession notice from its PDF, using where each word sits on the page."""
from __future__ import annotations

import re
from datetime import datetime

import customs
from pdf_text import PdfError, read_pdf

REFERENCE = re.compile(r"\d{6}[A-Z]")
ITEM = re.compile(r"((?:Chapter )?\d{2,5}(?:\.\d+)*)\)?(?: |$)")
CODES = {  # as the notices' own key prints them. Two notices use a code and leave out the key.
    "A": "General Approval", "CE": "Capital Equipment", "GT": "Goods in Transit", "IM": "Inputs to Manufacturing – Inability to Supply",
    "MS": "Manufacturers’ Samples", "RUC": "Revocation of Unused Concession", "S": "Shortfall of Other Than Manufacturing Inputs",
    "SMI": "Shortfall of Manufacturing Inputs", "SS": "Special Situation", "M": "Modification of Existing Concession",
    "X": "Administrative Amendment", "W": "Withdrawal of Existing Concession"}
HEADING = re.compile(r"(?i)(rates of duty.*|part( 2)? .*category|2 .*ref\. of|.*name and address of|.*notice no\..* [–-] cont.*|.*unclassified|\d+|item|tariff item|tariff)")
HEADER = re.compile(r"(?i)(tariff )?(item )?(proposed )?tariff concession\b.*\bno\.(?! ?\d)(?!.*\bnotice)")
END = re.compile(r"(?i)(\*? ?category of (approval|application)|any request for|dated at|note:)")
DATE = r"(\d{1,2}) ?(?:st |nd |rd |th )?(?:day of )?([A-Z][a-z]+) (\d{4})"
COMPANY = re.compile(r"(?i)\b(limited|ltd|lp|inc|incorporated|corporation|llc|company|group|university|council|society|trust|association|service|ministry|department|authority|board|hospital|co-operative|pty|plc)\b\.?")
RIGHT = {"normal": "duty_normal", "pref.": "duty_preferential", "ref": "part_2_ref", "ref.": "part_2_ref", "no.": "reference", "ref.no.": "reference",
         "from": "effective_from", "to": "effective_to", "appn": "category"}


class Unread(ValueError):
    """The document cannot be read as text."""


def lines_of(page: dict) -> list[list[tuple]]:
    """The page's words by line, top to bottom. Cells of one line can sit a point or two apart."""
    lines: list[tuple[float, float, list]] = []
    for row in sorted((row for row in page["rows"] if row["way"] == 0 and not row["hidden"]), key=lambda row: -row["y"]):
        words = [word for word in row["words"] if word[2].strip()]
        above, size, held = lines[-1] if lines else (9999, 0, [])
        raised = size < 0.75 * row["size"] and above - row["y"] < 5  # a raised 2 or "th" belongs to the line below it
        if above - row["y"] < 2.5 or raised:
            lines[-1] = (row["y"] if raised else above, max(size, row["size"]), held + words)
        elif words:
            lines.append((row["y"], row["size"], words))
    return [sorted(words) for _, _, words in lines]


def split_at(words: list[tuple], edge: float | None) -> list[tuple]:
    """Long text can touch the next column. Cut a word that runs over a column's left edge."""
    found = []
    for left, right, text, letters in words:
        cut = next((i for i, x in enumerate(letters) if i and edge is not None and x >= edge - 0.6), None) if len(letters) == len(text) else None
        if cut and left < edge - 3 and letters[cut] < edge + 4:
            found += [(left, letters[cut], text[:cut], letters[:cut]), (letters[cut], right, text[cut:], letters[cut:])]
        else:
            found.append((left, right, text, letters))
    return found


def columns(words: list[tuple]) -> dict | None:
    """Where the columns start, from the last line of the table's heading."""
    names = [word[2].casefold() for word in words]
    at = names.index("concession")
    first = at - 2 if at > 1 and names[at - 2] == "proposed" else at - 1
    if first < 0:
        return None
    applicant = names.index("applicant") if "applicant" in names else None
    centres = {RIGHT[name]: (left + right) / 2 for left, right, name in ((*word[:2], word[2].casefold()) for word in words[at + 1:]) if name in RIGHT}
    if "reference" not in centres:
        return None
    start = min(left for left, _right, name, _letters in words[at + 1:] if name.casefold() in RIGHT)
    if set(centres) == {"reference"} and applicant is None:  # declined: the rows keep columns that the heading leaves blank
        centres["part_2_ref"] = centres["reference"] - 35
        start = centres["reference"] - 110
    return {"goods": words[first][0] if "item" in names else None, "applicant": words[applicant - 1][0] if applicant else None,
            "right": start - (4 if "duty_normal" in centres else 12), "centres": centres}


def place(words: list[tuple], where: dict) -> dict[str, list[str]]:
    cells: dict[str, list[str]] = {}
    end = 0.0
    middle: list[str] = []
    for left, right, text, _letters in split_at(split_at(words, where["applicant"]), where["goods"]):
        if left >= where["right"]:
            name = min(where["centres"], key=lambda key: abs(where["centres"][key] - (left + right) / 2))
            if text in CODES:
                name = "category"
            elif name in ("reference", "part_2_ref"):
                middle.append(text)
                continue
            elif text == ".." and "duty_normal" not in where["centres"]:
                continue
        elif text == ".." or not text.strip("_"):
            continue
        elif where["applicant"] is not None and left >= where["applicant"] - 2:
            name = "applicant"
        elif where["goods"] is None:
            name = "category" if not cells and text in CODES and "category" not in where["centres"] else "goods"
        elif left >= where["goods"] - 2:
            name = "goods"
        else:
            name = "category" if not cells and text in CODES and "category" not in where["centres"] else "tariff_items"
        if cells.get(name) and left - end < 0.8 and name == "applicant":
            cells[name][-1] += text  # one word that was cut from the goods beside it
        else:
            cells.setdefault(name, []).append(text)
        end = right
    # Some notices swap these two, or break a reference in the middle, so they are told apart by their form.
    printed = "".join(word for word in middle if word.strip("."))
    found = re.fullmatch(r"(\d\d)?(\d{6}[A-Z])(\d\d)?", printed)
    if found:
        cells["reference"] = [found[2]]
        cells["part_2_ref"] = [found[1] or found[3] or ".."]
    elif printed:
        cells["reference"] = [printed]
    return cells


def company(lines: list[str]) -> str | None:
    """The applicant's name without its address. A name that is not plainly an organisation's is left out."""
    if len(lines) == 1 or re.match(r"\d", lines[1]):  # the street follows, so the first line is the whole name
        if re.search(r"(?i)\b(NZ|New Zealand)\b", lines[0]):
            return lines[0]
    for end in range(1, min(len(lines), 3) + 1):
        name = " ".join(lines[:end])
        found = list(COMPANY.finditer(name))
        if found and not re.match(r"(?i)\d|po box|level|unit", lines[end - 1]):
            return name[:found[-1].end()].strip()
    return None


def date_in(pattern: str, text: str) -> str | None:
    found = re.search(pattern, text, re.I)
    try:
        return datetime.strptime(" ".join(found.groups()), "%d %B %Y").date().isoformat() if found else None
    except ValueError:
        return None


def read(data: bytes) -> dict:
    """The notice's number, dates and rows, with anything that could not be read."""
    try:
        pages = read_pdf(data)
    except PdfError as exc:
        raise Unread(str(exc)) from exc
    problems = [f"page {page['page']}: {page['unreadable']}" for page in pages if page["unreadable"]]
    rows, codes, text = [], dict(CODES), []
    where = decision = None
    waiting = started = False
    early = None
    for page in pages:
        for words in lines_of(page):
            line = " ".join(word[2] for word in words)
            text.append(line)
            legend = re.search(r"(?:^|: )(\+|[A-Z]{1,3}) – (.+)$", line)
            if legend and not where:
                codes[legend[1]] = legend[2]
            if re.fullmatch(r"(?:[A-Z]+ )?SCHEDULE", line):
                where, decision, waiting, started = None, None, True, False
            elif END.match(line):
                legend = re.search(r": (\+|[A-Z]{1,3}) – (.+)$", line)
                if legend:
                    codes[legend[1]] = legend[2]
                if early:
                    problems.append(f"page {page['page']}: a table line belongs to no row: {early['goods'][:80]}")
                where, waiting, early = None, False, None
            elif HEADER.search(line):
                where = columns(words)
                if not where:
                    problems.append(f"page {page['page']}: a table has new columns")
                waiting = False
                if early:
                    problems.append(f"page {page['page']}: a table line belongs to no row: {early['goods'][:80]}")
                early = None
                started = bool(started and rows and rows[-1]["decision"] == decision)
            elif re.match(r"(?i)(tariff concessions? (approv|declin|withdr|modif)|applications for tariff)", line) and not where:
                decision = line
            elif waiting and decision is None and not re.search(r"(?i)rates of duty|\bref\b|^part\b", line):
                decision = line
            elif where and not HEADING.fullmatch(line):
                cells = place(words, where)
                more = {name: " ".join(cells.get(name, [])) for name in ("tariff_items", "goods", "applicant")}
                reference = cells.get("reference", [""])[0]
                # A second tariff item of the same row can repeat the row's category.
                again = rows and set(cells) == {"category", "tariff_items"} and " ".join(cells["category"]) == rows[-1]["category"]
                if REFERENCE.fullmatch(reference):
                    rows.append({"decision": decision, "tariff_items": [], "goods": [], "applicant": [], "no_items": where["goods"] is None,
                                 **{name: " ".join(cells.get(name, [])) or None for name in (*where["centres"], "category")}, "reference": reference})
                    if early and not more["goods"]:  # the text can sit a little higher than the rest of its row
                        for name, value in early.items():
                            rows[-1][name].append(value)
                        early = None
                    started = True
                elif started is None:
                    continue  # the rest of a row already named as unread
                elif not started and not early and more["goods"] and set(cells) <= set(more):
                    early = more
                    continue
                elif not started or not again and any(word != ".." for name in set(cells) - set(more) for word in cells[name]):
                    problems.append(f"page {page['page']}: a table line belongs to no row: {line[:80]}")
                    started = None
                    continue
                for name, value in more.items():
                    rows[-1][name].append(value)
        if any(row["way"] == 0 and row["hidden"] for row in page["rows"]):
            problems.append(f"page {page['page']}: some words may not be visible on the page, so they are left out")
    whole = " ".join(text)
    if "Applications Advertised for Objection" in whole:
        for row in rows:
            row["decision"] = "Applications Advertised for Objection"
    for row in rows:
        lines = [line for line in row.pop("applicant") if line]
        if lines:
            row["applicant"] = company(lines)
        row["goods"] = "\n".join(line for line in row["goods"] if line) or None
        items = " ".join(line for line in row["tariff_items"] if line)
        row["tariff_items"] = [part.strip() for part in re.split(r"\),?", items) if part.strip()] if ITEM.sub("", items) else ITEM.findall(items)
        row.update({name: None for name, value in row.items() if isinstance(value, str) and value and not value.strip(". ")})
        row["category_meaning"] = codes.get(row["category"] or "")
        no_items = row.pop("no_items")
        if not row["goods"] or not (row["tariff_items"] or no_items):
            problems.append(f"{row['reference']} has no {'goods' if not row['goods'] else 'tariff item'} that can be read")
    number = re.search(r"Notice (?:No\. ?(\d{4})/(\d+)|\(No\. ?(\d+)\) (\d{4}))", whole)
    return {"number": f"{number[1] or number[4]}/{int(number[2] or number[3]):02d}" if number else None,
            "dated": date_in(r"dated at \w+ this " + DATE, whole),
            "objections_close": date_in(r"closing date for objections:? " + DATE, whole), "rows": rows, "problems": problems}
