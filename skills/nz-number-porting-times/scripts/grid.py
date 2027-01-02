#!/usr/bin/env python3
"""Read ruled tables from the text and lines of a PDF page."""
from __future__ import annotations

from typing import Any

SLACK = 3.0  # points


def distinct(values: list[float]) -> list[float]:
    out: list[float] = []
    for value in sorted(values):
        if not out or value - out[-1] > SLACK:
            out.append(value)
    return out


def tables(lines: list[dict[str, Any]], rules: list[tuple[float, float, float, float]]) -> list[dict[str, Any]]:
    """Tables down the page: where each starts, and its rows as lists of cell text. A cell that spans columns is given in its first one."""
    across = [r for r in rules if r[2] - r[0] > 5 and r[3] - r[1] < SLACK]
    down = [r for r in rules if r[3] - r[1] > 5 and r[2] - r[0] < SLACK]
    found: list[dict[str, Any]] = []
    levels = distinct([r[1] for r in across])
    for top, bottom in zip(levels, levels[1:]):
        here = [r for r in down if r[1] < top + SLACK and r[3] > bottom - SLACK]
        edges = distinct([r[0] for r in here])
        if len(edges) < 3:
            continue
        if not found or abs(found[-1]["bottom"] - top) > SLACK or abs(found[-1]["left"] - edges[0]) > SLACK:
            found.append({"top": top, "left": edges[0], "right": edges[-1], "bands": []})
        found[-1]["bottom"] = bottom
        found[-1]["bands"].append((top, bottom, edges))
    for table in found:
        columns = max((edges for _, _, edges in table["bands"]), key=len)
        table["rows"] = []
        for top, bottom, _ in table.pop("bands"):
            cells: list[list[str]] = [[] for _ in columns[1:]]
            for line in lines:
                if top < line["y"] <= bottom and columns[0] <= line["x0"] < columns[-1]:
                    cells[max(i for i, edge in enumerate(columns[:-1]) if edge <= line["x0"] + 1)].append(line["text"])
            table["rows"].append([" ".join(" ".join(cell).split()) for cell in cells])
    return found
