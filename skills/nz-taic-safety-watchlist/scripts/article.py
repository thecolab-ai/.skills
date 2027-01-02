"""Reads one Watchlist article: the problem and solution box, the sections, and the inquiries it cites."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from pdf_lines import lines

INQUIRY, NUMBER = r"[ARM]O-\d{4}-\d{3}(?:/\d+)?", r"\d{3}/\d{2}"


def flow(parts: list[str]) -> str:
    """Join wrapped lines, keeping each bullet on a line of its own."""
    text = ""
    for part in parts:
        part = part.replace("\ufffd", "\u2022")
        text += part if not text or text.endswith("-") else ("\n" if part.startswith("\u2022") else " ") + part
    return text


def happened(title: str) -> str | None:
    found = re.search(r"(\d{1,2} [A-Z][a-z]+ \d{4})$", title)
    try:
        return datetime.strptime(found[1], "%d %B %Y").date().isoformat() if found else None
    except ValueError:
        return None


def references(found: list[str]) -> list[dict]:
    """Inquiries in the order cited. The status wording is kept whole: its order does not reliably match the numbers."""
    cited: dict[str, dict] = {}
    current, field = None, None
    for text in found:
        text = re.sub(rf"^\d+ (?={INQUIRY})", "", text)
        start = re.match(rf"({INQUIRY}):? ?(.*)$", text)
        if text.isdigit() or start and start[2].startswith("(see reference"):
            field = None
        elif start and re.fullmatch(r"\| TAIC", start[2]):
            if current and start[1] != current["inquiry"]:
                current["link_label"] = start[1]
            field = None
        elif start:
            again = start[1] in cited
            current = cited.setdefault(start[1], {"inquiry": start[1], "title": "", "recommendations": [], "recommendation_text": []})
            field = None if again else "title"
            if not again:
                current["title"] = start[2]
        elif current and re.match(r"(\(Superseded\) |Urgent )?[Ss]afety recommendations? ", text):
            current["recommendation_text"].append(text)
            field = "recommendation_text"
        elif current and field == "title":
            current["title"] = flow([current["title"], text])
        elif current and field:
            current[field][-1] = flow([current[field][-1], text])
        elif field is not None or not current:
            raise ValueError(f"unexpected reference {text[:60]!r}")
    for item in cited.values():
        item["occurred"] = happened(item["title"])
        item["recommendation_text"] = list(dict.fromkeys(item["recommendation_text"]))
        item["recommendations"] = list(dict.fromkeys(n for t in item["recommendation_text"] for n in re.findall(NUMBER, t)))
    return list(cited.values())


def read(data: bytes) -> dict[str, Any]:
    title, problem, solution, refs, first = [], [], [], [], []
    sections: list[dict] = []
    part, split, heading = "title", 0.0, False
    for line in lines(data):
        text, size, words = line["text"], line["size"], line["words"]
        if text.startswith("Te K\u014dmihana Tirotiro"):
            break  # the closing notice, the same in every article
        if text.startswith("References to reports"):
            part = "references"
        elif text.startswith("This safety concern was first published"):
            part = "first"
            first.append(text)
        elif part == "first":
            first.append(text)
        elif part == "references":
            refs.append(text)
        elif size < 8:
            continue  # reference marks
        elif part == "title" and text == "What is the problem? What is the solution?":
            part, split = "box", [w[0] for w in words if w[1] == "What"][1]
        elif part == "title":
            title.append(text)
        elif part == "box" and not any(w[0] < split - 4 and w[2] > split - 8 for w in words):
            for side, kept in ((problem, [w[1] for w in words if w[0] < split - 4]), (solution, [w[1] for w in words if w[0] >= split - 4])):
                if kept:
                    side.append(" ".join(kept))
        elif size >= 18:
            if heading:
                sections[-1]["heading"] += " " + text
            else:
                sections.append({"heading": text, "lines": []})
            heading, part = True, "body"
            continue
        else:
            if not sections:
                sections.append({"heading": "Introduction", "lines": []})
            sections[-1]["lines"].append(text)
            part = "body"
        heading = False
    edition = re.fullmatch(r"Watchlist (\d{4})", title[0]) if title else None
    if not edition or not problem or not solution or not refs or not first or any(not s["lines"] for s in sections):
        raise ValueError("the article is not laid out as expected")
    inquiries = references(refs)
    if {m for t in refs for m in re.findall(INQUIRY, t)} - {r[k] for r in inquiries for k in ("inquiry", "link_label") if k in r}:
        raise ValueError("some cited inquiries could not be read")
    return {"edition": int(edition[1]), "title": " ".join(title[1:]), "problem": flow(problem), "solution": flow(solution),
            "sections": [{"heading": s["heading"], "text": flow(s["lines"])} for s in sections],
            "first_listed": flow(first), "inquiries": inquiries}
