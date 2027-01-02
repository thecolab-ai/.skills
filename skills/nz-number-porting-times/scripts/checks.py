#!/usr/bin/env python3
"""Offline checks on real pages cut from the published PDFs. Page numbers here are those of the cut file."""
from contextlib import contextmanager
from datetime import date
from unittest import mock

import cli
import support
from harness import FIXTURES, check, offline, text

LIVE_PROBES = (
    (("times",), 10),
    (("rules", "port"), 100),
)
TERMS, DECISION = "Attachment-B-10-December-2026.pdf", "2026-NZCC25-10-December-2026.pdf"
INDEX = "/local-and-mobile-number-portability/"
PAGES = {INDEX: (FIXTURES / "index.html").read_bytes(), TERMS: (FIXTURES / "terms.pdf").read_bytes(), DECISION: (FIXTURES / "determination.pdf").read_bytes()}


@contextmanager
def reworded(old: str, new: str):
    """The PDFs with one piece of text changed."""
    real, hits = cli.Pdf.layout, []

    def layout(self, index):
        lines, rules = real(self, index)
        hits.extend(line for line in lines if old in line["text"])
        return [{**line, "text": line["text"].replace(old, new)} for line in lines], rules

    with mock.patch.object(cli.Pdf, "layout", layout):
        yield
    assert hits, old


def run() -> None:
    with mock.patch.object(support, "today", lambda: date(2026, 12, 30)):
        checks()


def checks() -> None:
    code, data = offline(PAGES, "rules", "--paragraph", "20")
    check("unread paragraph is not a nonexistent one", code == 6, data)
    with reworded("Port Withdrawal Process Timing Table", "Modified Process Timing Table"):
        code, data = offline(PAGES, "times")
        check("missing stage", code == 6 or not data["meta"]["complete"], data["meta"])
        code, data = offline(PAGES, "times", "--stage", "withdrawal")
        check("valid stage absent from source", code == 6, data)
    from pathlib import Path
    guide = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
    check("licence link and exception", "https://www.comcom.govt.nz/using-our-website/copyright/" in guide and "third-party" in guide)
    code, data = offline(PAGES, "times")
    rows = {(r["stage"], r["steps"]): r for r in data["results"]}
    row = rows["Port Request", "PR4 to PR6"]
    check("the old provider's answer, each type in its own column", code == 0 and (row["simple_mobile"], row["complex_mobile"], row["simple_landline"], row["complex_landline"]) ==
          ("Within 30 Working Minutes", "Within two Business Days", "Within four Working Hours", "Within two Business Days"), row)
    check("notice", rows["Port Request", "PR3 to PR8"]["simple_mobile"] == "RFS Date minimum one hour notice, maximum 30 days", rows)
    check("the switch", rows["Port Activation", "PA3 to PA7"]["simple_mobile"].startswith("Within 40 Working Minutes of PA3") and rows["Port Activation", "PA3 to PA7"]["simple_landline"].startswith("Within 5 Working Hours of PA3"), rows)
    check("neighbouring cells stay apart", rows["Approved Port Change", "APC7 and APC8"]["complex_mobile"] == "Every Two Working Hours", rows)
    check("a table with one column covers every type", rows["Port Withdrawal", "PW3 to PW5"]["complex_landline"] == "Within two Working Hours.", rows)
    meta = data["meta"]
    check("decision number from the document, not the file name", meta["decision"] == "[2026] NZCC 55" and meta["in_force_from"] == "2026-12-20" and meta["expires_mobile"] == "2031-12-19" and meta["latest_data"] == "2026-12-10", meta)
    check("all rows read", len(rows) == 13 and meta["complete"] and "skipped_records" not in meta, meta)
    check("the terms' own conflict is named", len(meta["warnings"]) == 1 and "30 Working Minutes" in meta["warnings"][0] and "one Working Hour" in meta["warnings"][0], meta)

    code, data = offline(PAGES, "steps")
    rows = {(r["stage"], r["who"].split(" (")[0]): r for r in data["results"]}
    row = rows["Port Activation", "old network"]
    check("service levels", len(rows) == 12 and (row["simple_mobile"], row["simple_landline"], row["complex_mobile"]) == ("Within ten Working Minutes", "Within one Working Hour", "Within four Working Hours"), row)
    row = rows["Port Withdrawal", "old network"]
    check("a row that runs over the page", row["action"] == "Confirming Port Withdrawal (PW3 to PW5)" and row["complex_landline"] == "Within two Working Hours", row)
    check("words split at a cell's edge are mended", rows["Port Request", "new provider"]["action"].startswith("Reviews LSP response and Approves/Rejects"), rows)
    code, data = offline(PAGES, "steps", "--stage", "request", "--type", "simple-landline")
    check("type and stage filters", [r["simple_landline"] for r in data["results"]] == ["Within four Working Hours"] * 2 and "simple_mobile" not in data["results"][0] and "warnings" not in data["meta"], data)
    code, data = offline(PAGES, "steps", "--type", "simple-landline")
    check("a conflict on another type is not raised", "warnings" not in data["meta"], data["meta"])
    code, data = offline(PAGES, "times", "--limit", "1")
    check("a cut list says so", data["meta"]["returned"] == 1 and data["meta"]["total"] == 13 and not data["meta"]["complete"], data["meta"])

    code, data = offline(PAGES, "rules", "business days")
    first = data["results"][0]
    check("Saturdays", first["title"] == "Business Day" and "includes Saturdays" in first["text"], first)
    check("missing paragraphs are named", "PARTIAL: paragraph(s)" in str(data["meta"]["warnings"]) and not data["meta"]["complete"], data["meta"])
    code, data = offline(PAGES, "rules", "--paragraph", "35")
    check("one paragraph, whole", len(data["results"]) == 1 and data["results"][0]["title"] == "After Hours Porting" and data["results"][0]["text"].endswith("Bilateral Agreement."), data)
    code, data = offline(PAGES, "rules", "unicorn")
    check("no match is an empty answer", code == 0 and data["results"] == [], data)
    code, data = offline(PAGES, "decision")
    row = data["results"][0]
    check("decision", row["in_force_today"] and row["issued"] == "2026-12-10" and len(row["documents"]) == 4 and row["terms_url"].endswith(TERMS), row)

    for bad in (("rules",), ("rules", " "), ("rules", "--paragraph", "9999"), ("times", "--type", "mobile"), ("steps", "--stage", "billing")):
        code, data = offline(PAGES, *bad)
        check(f"refuses {' '.join(bad)}", code == 2 and data["error"]["message"], data)

    with reworded("PA12", "??"):
        code, data = offline(PAGES, "times")
    check("one odd row is named and the rest returned", code == 0 and len(data["results"]) == 12 and data["meta"]["skipped_records"] == 1 and "Confirm Network Update" in str(data["meta"]["warnings"]), data["meta"])
    with reworded("Simple Mobile", "Simple Satellite"):
        code, data = offline(PAGES, "times")
    check("changed columns are never guessed", code == 6 or not any(r["stage"] == "Port Request" for r in data["results"]), data)
    with reworded("NZCC 55", "NZCC 56"):
        code, data = offline(PAGES, "decision")
    check("the number is read, not assumed", data["results"][0]["decision"] == "[2026] NZCC 56", data)
    with reworded("commencement date shall", "starting date may"):
        code, data = offline(PAGES, "times")
    check("no start date is an error", code == 6 and "start date" in data["error"]["message"], data)
    index = PAGES[INDEX].decode()
    code, data = offline({**PAGES, INDEX: index.replace("Attachment-B", "Annex-B").encode()}, "times")
    check("a page without the terms is an error", code == 6 and "Attachment B" in data["error"]["message"], data)
    newer = index.replace("Attachment-C-10-December-2026", "Amendment-3-May-2027")
    code, data = offline({**PAGES, INDEX: newer.encode()}, "times")
    check("a newer document is pointed out", "Amendment 3 May 2027" in str(data["meta"]["warnings"]), data["meta"])
    code, data = offline({**PAGES, TERMS: b"<html>sorry</html>"}, "times")
    check("a page in place of the PDF is an error", code == 6 and "not a PDF" in data["error"]["message"], data)
    code, data = offline({**PAGES, TERMS: PAGES[TERMS][:30000]}, "times")
    check("a cut-off PDF is an error", code == 6, data)
    code, data = offline({**PAGES, TERMS: support.SkillError(4, "network error: blocked")}, "times")
    check("a block is reported", code == 4 and data["error"]["type"] == "blocked", data)
    for when, word in ((date(2026, 12, 15), "NOT YET IN FORCE"), (date(2032, 1, 1), "STALE")):
        with mock.patch.object(support, "today", lambda when=when: when):
            code, data = offline(PAGES, "times")
        check(word, word in str(data["meta"]["warnings"]), data["meta"])
    check("plain text", "Port Request | LSP responds to Port Request | Within 30 Working Minutes" in text(PAGES, "times", "--type", "simple-mobile"))


if __name__ == "__main__":
    run()
