#!/usr/bin/env python3
"""Read the switching tables of the Commerce Commission's telecommunications satisfaction reports."""
from __future__ import annotations

import re
from typing import Iterable

WAVE = re.compile(r"^(Jan|Jul)\w*\s*[-–]\s*(Jun|Dec)\w*\s+(?:20)?(\d{2})$", re.I)
VALUE = re.compile(r"^(\d{1,3})\s?%$|^n/a$", re.I)
COUNT = re.compile(r"^(?:\d{1,3}(?:,\d{3})+|\d+)$|^too small to report$", re.I)
TITLES = {"switching providers": "switching", "changing plans with same provider": "plans"}
MEASURES = (("changed mobile", "changed"), ("changed broadband", "changed"), ("communications you received", "satisfied_with_communications"),
            ("i received the plan", "agreed_plan_was_as_told"), ("information provided", "satisfied_with_information"),
            ("overall process", "satisfied_with_process"), ("process of changing", "satisfied_with_process"))


def wave(text: str) -> dict | None:
    """'Jan-Jun 26' as a survey period. The first half is waves ending in June."""
    found = WAVE.match(text.strip())
    if not found:
        return None
    first, year = found[1].lower() == "jan", 2000 + int(found[3])
    if (found[2].lower() == "jun") != first:
        return None
    return {"survey_period": f"{'January to June' if first else 'July to December'} {year}", "period_end": f"{year}-{'06-30' if first else '12-31'}"}


def visible(row: dict) -> list[str]:
    """The row's cells without the white-on-colour labels beside the table."""
    return [text.strip() for text, why in row["cells"] if not why and text.strip()]


def measure_of(label: str) -> str | None:
    low = label.casefold()
    return next((name for words, name in MEASURES if words in low), None)


def tables(rows: list[dict]) -> Iterable[tuple[list[dict], list[dict]]]:
    """Each table on a page: its survey periods and its rows."""
    waves, body = None, []
    for row in rows:
        cells = visible(row)
        heads = [w for w in map(wave, cells) if w]
        if len(heads) >= 2:
            if waves:
                yield waves, body
            waves, body = heads, []
        elif waves:
            body.append({"y": row["y"], "size": row["size"], "cells": cells})
    if waves:
        yield waves, body


def read_table(waves: list[dict], body: list[dict]) -> tuple[list[dict], list[str]]:
    """Rows of one table. A label can run over the lines above and below its figures, so each line goes to the nearest figures."""
    lines, problems = [], []
    for row in body:
        tail = row["cells"][-len(waves):]
        if sum(bool(VALUE.match(c)) for c in row["cells"]) >= 2 and (
                len(tail) != len(waves) or not all(VALUE.match(c) for c in tail)
                or any(VALUE.match(c) for c in row["cells"][:-len(waves)])
                or any(c[0].isdigit() and int(c.rstrip("% ")) > 100 for c in tail)):
            problems.append(" ".join(row["cells"]))
            continue
        if len(tail) == len(waves) and all(VALUE.match(c) for c in tail):
            lines.append({**row, "values": tail, "label": [(row["y"], " ".join(row["cells"][:-len(waves)]))]})
    for row in body:
        if any(row["y"] == line["y"] for line in lines) or not row["cells"] or not lines or any(VALUE.match(c) for c in row["cells"]):
            continue
        near = min(lines, key=lambda line: abs(line["y"] - row["y"]))
        if abs(near["y"] - row["y"]) < 1.6 * near["size"]:
            near["label"].append((row["y"], " ".join(row["cells"])))
    out = []
    for line in lines:
        label = " ".join(" ".join(text for _, text in sorted(line["label"], key=lambda part: -part[0])).split())
        name = measure_of(label)
        if not name:
            problems.append(label or "a row without a label")
            continue
        out.append({"measure": name, "label": label, "values": [
            {**when, "percent": int(value.rstrip("% ")) if value[0].isdigit() else None} for when, value in zip(waves, line["values"])]})
    return out, problems


def read_report(pages: Iterable[dict]) -> dict:
    """All switching and plan-change tables, and how many people were asked."""
    records, bases, problems = [], {}, []
    for page in pages:
        rows = [r for r in page["rows"] if r["way"] == 0]
        words = [" ".join(visible(r)) for r in rows]
        customers = "residential" if "RESIDENTIAL" in words else "sme" if "SME" in words else None
        topic = next((TITLES[w.casefold()] for w in words if w.casefold() in TITLES), None)
        if topic and customers:
            for waves, body in tables(rows):
                found, odd = read_table(waves, body)
                problems += [f"page {page['page']}: could not read '{text[:80]}'" for text in odd]
                service = next((s for r in found if r["measure"] == "changed" for s in ("mobile", "broadband") if f"changed {s}" in r["label"].casefold()), None)
                if not service:
                    problems.append(f"page {page['page']}: a table without a 'Changed ...' row left out")
                    continue
                records += [{"topic": topic, "customers": customers, "service": service, **r, "page": page["page"]} for r in found]
        heading = next((w for w in words if w.casefold().endswith("base sizes") and "•" not in w), None)
        if heading:
            group = "sme" if heading.upper().startswith("SME") else "residential"
            for waves, body in tables(rows):
                for row in body:
                    label = re.match(r"Switch (Plans|Providers) (Mobile|Broadband) n=", row["cells"][0]) if row["cells"] else None
                    tail = row["cells"][-len(waves):]
                    if label and len(row["cells"]) == len(waves) + 1 and all(COUNT.match(c) for c in tail):
                        key = ("plans" if label[1] == "Plans" else "switching", group, label[2].lower())
                        bases[key] = {w["period_end"]: int(c.replace(",", "")) for w, c in zip(waves, tail) if c[0].isdigit()}
    for record in records:
        if record["measure"] != "changed":
            asked = bases.get((record["topic"], record["customers"], record["service"]), {})
            for value in record["values"]:
                value["respondents"] = asked.get(value["period_end"]) if value["percent"] is not None else None
    return {"records": records, "problems": problems}
