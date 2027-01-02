#!/usr/bin/env python3
"""Turns the summary tables of a Measuring Broadband New Zealand report into rows."""
from __future__ import annotations

import re
from typing import Any

from pdftext import Pdf
from support import changed, tidy

# table -> (words in its title, column -> words in its heading, label columns that can span rows)
TABLES = {
    "plans": (r"^Table \d+: Download, Upload and Latency Performance by Plan", {
        "plan": r"^Plan$", "area": r"^SFA Area", "time": r"^Peak or", "units": r"^Number of", "download": r"Download", "upload": r"Upload", "latency": r"Latency"},
        ("plan", "area", "time")),
    "providers": (r"^Table \d+: .*Latency Summary by", {
        "plan": r"^Plan$", "provider": r"^RSP$", "time": r"^Peak or", "units": r"^Number of", "download": r"Download", "upload": r"Upload", "latency": r"Latency"},
        ("plan", "provider", "time")),
    "video": (r"^Table \d+: Latency to .*Video Conferencing", {
        "service": r"^Video Conferencing", "provider": r"^RSP$", "units": r"^Number of", "latency": r"Latency"}, ("service", "tier", "provider")),
}
OPTIONAL = {"tier": r"^Free or Paid$"}  # only in the older reports
UNITS = {"download": "Mbps", "upload": "Mbps", "latency": "ms"}


def middle(run: dict[str, Any]) -> float:
    return (run["x0"] + run["x1"]) / 2


def borders(rules: list[tuple], x: float) -> list[float]:
    """Heights where one table cell ends and the next begins at this x: two thin lines side by side, or one in some reports."""
    lines = sorted({round(top, 2) for left, top, right, bottom in rules if left <= x <= right and bottom - top < 1.7 and right - left < 300})
    return [(a + b) / 2 for a, b in zip(lines, lines[1:]) if 0.3 < b - a < 2.2] or lines


def read_page(lines: list[dict[str, Any]], rules: list[tuple], name: str, centres: dict[str, float] | None, last: dict[str, str],
              skipped: list[str], where: str) -> tuple[list[dict[str, Any]], dict[str, float] | None]:
    title, headings, spanning = TABLES[name]
    start = next((run for run in lines if re.search(title, run["text"])), None)
    named = bool(start)
    if centres and not start and re.search("|".join(headings.values()), lines[0]["text"] if lines else ""):
        start = {"y": lines[0]["y"] - 1, "text": "the continued table"}  # some reports repeat the headings on the next page
    if start:
        lines = [run for run in lines if run["y"] > start["y"]]
        level = next((run["y"] for run in lines if re.search(headings["units"], run["text"])), start["y"] + 40)
        head = {column: min((run for run in lines if run["y"] < start["y"] + 90 and re.search(words, run["text"])), key=lambda run: abs(run["y"] - level), default=None)
                for column, words in headings.items()}
        if missing := [column for column, run in head.items() if run is None]:
            raise changed(f"{start['text'][:60]!r} has no heading for: {', '.join(missing)}")
        head.update({column: run for column, words in OPTIONAL.items() if (run := next((run for run in lines if abs(run["y"] - level) < 15 and re.search(words, run["text"])), None))})
        centres = {column: middle(run) for column, run in head.items()}
        floor = max(run["y"] for run in head.values()) + 1
        lines = [run for run in lines if run["y"] > floor and not re.match(r"\(?(Mbps|ms)\)$|(Peak|Units|Download|Upload|Latency)( \((Mbps|ms)\))?$|RSP$|Only$", run["text"]) or
                 (run["text"] == "Peak" and any(re.match(r"\d", other["text"]) for other in lines if abs(other["y"] - run["y"]) < 2))]
    if centres is None:
        return [], None
    if other := next((run["y"] for run in lines if re.match(r"Table \d+:|Prepared for the", run["text"])), None):
        lines = [run for run in lines if run["y"] < other - 1]
    cells: dict[str, list[dict[str, Any]]] = {column: [] for column in centres}
    for run in lines:
        nearest = min(centres, key=lambda column: abs(centres[column] - middle(run)))
        if abs(centres[nearest] - middle(run)) < 45:
            cells[nearest].append(run)
    anchors = [run for run in cells["units"] if re.fullmatch(r"\d[\d,]*", run["text"])]
    for column in UNITS:
        for run in cells.get(column, []):
            if re.fullmatch(r"\d[\d,.]* ?(?:Mbps|ms)", run["text"]) and not any(abs(run["y"] - anchor["y"]) < 3 for anchor in anchors):
                skipped.append(f"{where}, {column} without a readable sample size")
    labels = {}
    spanning = tuple(column for column in spanning if column in centres)
    for column in spanning:
        edges = [0.0, *borders(rules, centres[column]), 10_000.0]
        labels[column] = []
        for top, bottom in zip(edges, edges[1:]):
            inside = [run for run in cells[column] if top < run["y"] - run["size"] / 3 < bottom]
            covered = [run["y"] for run in anchors if top < run["y"] - run["size"] / 3 < bottom]
            if covered:
                text = " ".join(run["text"] for run in inside)
                if any(b["y"] - a["y"] > 1.7 * a["size"] for a, b in zip(inside, inside[1:])):
                    text = ""  # words of more than one label, so a border was missed
                centre = sum((run["y"] for run in inside), 0.0) / len(inside) if inside else None
                labels[column].append((covered, text, centre))
    rows = []
    for anchor in anchors:
        row: dict[str, Any] = {"units": int(anchor["text"].replace(",", ""))}
        doubt = None
        for column in spanning:
            covered, text, centre = next(group for group in labels[column] if anchor["y"] in group[0])
            if text and centre is not None and abs(centre - (covered[0] + covered[-1]) / 2) > 9:
                doubt = f"the {column} label is not beside its rows"
            row[column] = text or (last.get(column, "") if covered[0] == anchors[0]["y"] and not named and centre is None else "")
        for column, unit in UNITS.items():
            if column in centres:
                found = [run["text"] for run in cells[column] if abs(run["y"] - anchor["y"]) < 3]
                match = re.fullmatch(rf"(\d[\d,]*(?:\.\d+)?) ?{unit}", found[0]) if len(found) == 1 else None
                if found and not match:
                    doubt = f"unreadable {column}"
                row[column] = tidy(float(match[1].replace(",", ""))) if match else None
        empty = [column for column in ("plan", "service", "provider", "tier", "area") if column in centres and not row[column]]
        if empty:
            doubt = f"no {empty[0]}"
        if doubt:
            skipped.append(f"{where}, a row with {anchor['text']} units: {doubt}")
            last.clear()
            continue
        last.update({column: row[column] for column in spanning})
        rows.append(row)
    return rows, centres


def read_table(pdf: Pdf, name: str, skipped: list[str]) -> list[dict[str, Any]]:
    """The summary tables stand at the back of the report, one after another."""
    rows: list[dict[str, Any]] = []
    centres, last = None, {}
    layouts = {}
    for index in range(pdf.count - 1, max(-1, pdf.count - 21), -1):  # find the page with the title, from the back
        layouts[index] = pdf.layout(index)
        if any(re.search(TABLES[name][0], run["text"]) for run in layouts[index][0]):
            break
    else:
        raise changed(f"the report has no summary table for '{name}' on its last pages")
    while index < pdf.count:
        lines, rules = layouts.get(index) or pdf.layout(index)
        if centres is not None and any(re.match(r"Table \d+:", run["text"]) for run in lines[:3]):
            break
        found, centres = read_page(lines, rules, name, centres, last, skipped, f"page {index + 1}")
        rows += found
        index += 1
    if not rows:
        raise changed(f"the summary table for '{name}' has no readable rows")
    return rows
