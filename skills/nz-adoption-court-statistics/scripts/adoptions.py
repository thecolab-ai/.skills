"""Read the Ministry of Justice's children adopted workbook."""
from __future__ import annotations

import re
import unicodedata

from xlsx import Changed, Workbook

AREA_TOTAL = "Justice service area total"


def fold(text: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", plain))


def count(text: str | None) -> int | None:
    """A dash is the source's mark for no information. Zero is printed as 0."""
    if text is None or text in {"-", "\u2013"}:
        return None
    value = float(text)
    if value < 0 or value != int(value):
        raise ValueError(text)
    return int(value)


def year_columns(row: dict[int, str]) -> dict[int, int]:
    """{column: June year} for headings such as 2024/2025."""
    found = {}
    for col, text in row.items():
        match = re.fullmatch(r"(20\d\d)/(20\d\d)", text)
        if match:
            if int(match[2]) != int(match[1]) + 1:
                raise Changed(f"unexpected year heading {text!r}")
            found[col] = int(match[2])
    return found


def header(rows, *labels: str) -> int:
    for r in sorted(rows):
        if all(rows[r].get(i + 1) == label for i, label in enumerate(labels)) and year_columns(rows[r]):
            return r
    raise Changed(f"the table headed {labels[0]!r} was not found")


def labelled(rows, head: int, name: str) -> dict[int, int | None]:
    """{year: count} from the row with this label, at or below a heading row."""
    columns = year_columns(rows[head])
    for r in range(head, head + 8):
        if rows.get(r, {}).get(1) == name:
            return {year: count(rows[r].get(col)) for col, year in columns.items()}
    raise Changed(f"the {name!r} row was not found")


def by_court(rows) -> tuple[dict[tuple[str, str], dict[int, int | None]], list[dict]]:
    """({(area, court): {year: count}}, unreadable cells)."""
    head = header(rows, "Justice service area", "Court")
    columns, output, skipped = year_columns(rows[head]), {}, []
    for r in range(head + 1, max(rows) + 1):
        area, court = rows.get(r, {}).get(1), rows.get(r, {}).get(2)
        if not area or not court:
            continue
        figures = {}
        for col, year in columns.items():
            try:
                figures[year] = count(rows[r].get(col))
            except ValueError:
                skipped.append({"court": court, "year": year, "reason": "the figure is not a whole number"})
        output[area, court] = figures
    if not any(court == AREA_TOTAL for _, court in output):
        raise Changed("the court table has no area totals, so it may be cut short")
    return output, skipped


class Adoptions:
    def __init__(self, body: bytes):
        book = Workbook(body)
        filed, granted = book.sheet("1.Adoption applications"), book.sheet("2.Granted applications")
        self.filed, bad_filed = by_court(filed)
        self.granted, bad_granted = by_court(granted)
        self.skipped = [{"measure": "filed", **s} for s in bad_filed] + [{"measure": "granted", **s} for s in bad_granted]
        head = next((r for r in sorted(filed) if year_columns(filed[r])), None)
        outcome = header(granted, "Application outcome")
        self.national = {"filed": labelled(filed, head, "Total applications"), "granted": labelled(granted, outcome, "Granted"),
                         "not_granted": labelled(granted, outcome, "Not granted"),
                         "decided": labelled(granted, outcome, "Total applications with an outcome")}
        self.children = book.sheet("3.Gender")
        self.years = sorted(self.national["filed"])
        if set(self.years) != set(self.national["granted"]):
            raise Changed("applications filed and granted cover different years")

    def places(self) -> list[tuple[str, str]]:
        """Courts and area totals in the source's order. A court can be in one table only."""
        return list(dict.fromkeys([*self.filed, *self.granted]))

    def record(self, place: tuple[str, str], year: int) -> dict:
        area, court = place
        return {"court": court, "area": area, "june_year": year, "filed": self.filed.get(place, {}).get(year),
                "granted": self.granted.get(place, {}).get(year)}

    def profile(self, year: int) -> list[dict]:
        """Children in granted applications by gender and age."""
        head = next((r for r in sorted(self.children) if year_columns(self.children[r])), None)
        if head is None or self.children.get(head - 1, {}).get(2) != "Number of children":
            raise Changed("the gender and age table has a new layout")
        # The first set of years holds numbers, the second percentages.
        col = min(c for c, y in year_columns(self.children[head]).items() if y == year)
        rows, group = [], None
        for r in range(head + 1, max(self.children) + 1):
            row = self.children.get(r, {})
            label = row.get(1)
            if not label:
                continue
            if col not in row:
                group = label
            elif group:
                rows.append({"category": label, "by": group.lower(), "june_year": year, "children": count(row[col])})
        if {r["by"] for r in rows} != {"gender", "age group"}:
            raise Changed("the gender and age table has lost a section")
        return rows
