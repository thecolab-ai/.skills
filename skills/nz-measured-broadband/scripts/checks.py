#!/usr/bin/env python3
"""Offline checks on real report pages, trimmed of pictures and fonts."""
from datetime import date
from typing import Any, Callable
from unittest import mock

import support
from harness import FIXTURES, check, offline, text
from pdftext import Lexer, Pdf, unpredict

LIVE_PROBES = (
    (("plans",), 12),
    (("providers",), 8),
    (("video", "--report", "28"), 25),
)
PAGES: dict[str, Any] = {
    "/reports-from-measuring-broadband-new-zealand/": (FIXTURES / "index.html").read_bytes(),
    "MBNZ-Report-29-October-2026.pdf": (FIXTURES / "report29.pdf").read_bytes(),
    "Report-24-June-2025.pdf": (FIXTURES / "report24.pdf").read_bytes(),
}


def altered(change: Callable[[dict[str, Any]], Any]):
    """The same pages with some words changed."""
    real = Pdf.layout

    def layout(self: Pdf, index: int):
        lines, rules = real(self, index)
        for run in lines:
            change(run)
        return lines, rules
    return mock.patch.object(Pdf, "layout", layout)


def swap(old: str, new: str) -> Callable[[dict[str, Any]], Any]:
    return lambda run: run.update(text=new) if run["text"] == old else None


def run() -> None:
    check("unknown Starlink tier", offline(PAGES, "plans", "--plan", "Starlink 999")[0] == 2)
    with altered(swap("270", "?")):
        code, data = offline(PAGES, "plans")
    check("missing box count cannot silently lose rows", code == 0 and not data["meta"]["complete"])
    page = next(iter(PAGES))
    code, data = offline({**PAGES, page: PAGES[page].replace(b"Report 29", b"Report 29 revised")}, "reports")
    check("do not silently choose an older report", code == 6)
    with altered(swap("40", "25")):
        code, data = offline(PAGES, "providers", "--provider", "One NZ")
    check("small provider samples are flagged", code == 0 and "30 homes" in str(data["meta"].get("warnings")))
    from pathlib import Path
    guide = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
    check("licence link and exception", "https://www.comcom.govt.nz/using-our-website/copyright/" in guide and "third-party" in guide)
    with mock.patch.object(support, "today", lambda: date(2026, 12, 30)):
        checks()


def checks() -> None:
    code, data = offline(PAGES, "plans")
    rows = {(r["plan"], r["area"], r["time"]): r for r in data["results"]}
    check("every row of the plan table", code == 0 and len(rows) == len(data["results"]) == 20 and "skipped_records" not in data["meta"], data)
    row = rows["Fibre 500", "Fibre Areas", "peak"]
    check("published figures", (row["homes_tested"], row["download_mbps"], row["upload_mbps"], row["latency_ms"]) == (270, 511, 109, 6), row)
    row = rows["4G Fixed Wireless", "Non-Fibre Areas", "peak"]
    check("names over several rows and lines", (row["homes_tested"], row["download_mbps"], row["upload_mbps"], row["latency_ms"]) == (22, 37, 14, 46), row)
    row = rows["WISP Fixed Wireless", "All Areas", None]
    check("a plan without speeds stays blank and is named", row["homes_tested"] == 57 and row["download_mbps"] is None and "WISP" in str(data["meta"]["warnings"]), data["meta"])
    check("dates", (data["meta"]["tested_from"], data["meta"]["latest_data"], data["meta"]["report"], data["meta"]["published"]) == ("2026-07-01", "2026-07-31", 29, "2026-10"), data["meta"])
    code, data = offline(PAGES, "plans", "--plan", "Starlink", "--time", "peak")
    check("Starlink", [(r["plan"], r["download_mbps"]) for r in data["results"]] == [("LEO Satellite (100 Mbps)", 92), ("LEO Satellite (Max)", 253)], data)
    code, data = offline(PAGES, "plans", "--plan", "starlink max")
    check("one Starlink plan", {r["plan"] for r in data["results"]} == {"LEO Satellite (Max)"} and len(data["results"]) == 2, data)

    code, data = offline(PAGES, "providers", "--provider", "One NZ")
    check("provider", [(r["plan"], r["time"], r["download_mbps"], r["latency_ms"]) for r in data["results"]] == [("Fibre 500", "all day", 527, 4), ("Fibre 500", "peak", 526, 4)], data)
    code, data = offline(PAGES, "providers")
    check("every provider row", len(data["results"]) == 14 and {r["provider"] for r in data["results"]} == {"2degrees & Slingshot", "Mercury", "One New Zealand", "Spark", "Sky New Zealand"}, data)
    code, data = offline(PAGES, "providers", "--provider", "Mercury", "--plan", "Fibre Max")
    check("a provider not listed on a plan is an empty answer or a clear error", (code, data.get("results")) == (0, []) or code == 2, data)
    code, data = offline(PAGES, "video", "--service", "goto", "--provider", "Mercury")
    check("video", [(r["homes_tested"], r["latency_ms"]) for r in data["results"]] == [(75, 204)], data)
    code, data = offline(PAGES, "video")
    check("every video row", len(data["results"]) == 25, data)

    code, data = offline(PAGES, "plans", "--report", "24")
    rows = {(r["plan"], r["area"], r["time"]): r["download_mbps"] for r in data["results"]}
    check("an older report with single borders and a second page", len(rows) == 26 and rows["Fibre 50", "Fibre Areas", "peak"] == 52 and rows["LEO Satellite (Lite)", "Non-Fibre Areas", "peak"] == 162, data)
    check("dates in two months", (data["meta"]["tested_from"], data["meta"]["tested_to"]) == ("2025-04-01", "2025-05-06"), data["meta"])
    code, data = offline(PAGES, "reports", "--limit", "3")
    check("reports", [r["report"] for r in data["results"]] == [29, 28, 27] and data["meta"]["total"] == 11 and not data["meta"]["complete"], data)

    for bad, words in ((("plans", "--plan", "Fibre 1000"), "Fibre Max"), (("providers", "--provider", "Contact"), "Mercury"), (("plans", "--report", "5"), "19 to 29"),
                       (("video", "--service", "Slack"), "Zoom"), (("plans", "--time", "night"), "invalid choice")):
        code, data = offline(PAGES, *bad)
        check(f"refuses {' '.join(bad)}", code == 2 and words in data["error"]["message"], data)

    with altered(swap("253 Mbps", "about 250")):
        code, data = offline(PAGES, "plans")
    check("one unreadable figure is named and the rest returned", code == 0 and len(data["results"]) == 19 and data["meta"]["skipped_records"] == 1 and "51 units" in str(data["meta"]["warnings"]), data["meta"])
    with altered(lambda run: run.update(y=run["y"] + 30) if run["text"] == "Mercury" else None):
        code, data = offline(PAGES, "providers")
    check("a name away from its rows is not guessed", code == 0 and data["meta"]["skipped_records"] >= 2 and all(r["provider"] != "Mercury" for r in data["results"]), data)
    with altered(swap("Table 3: Download, Upload and Latency Performance by Plan", "Table 3: Something else")):
        code, data = offline(PAGES, "plans")
    check("a missing table is an error", code == 6 and "no summary table" in data["error"]["message"], data)
    with altered(lambda run: run.update(text=run["text"].replace("Number of", "Count of"))):
        code, data = offline(PAGES, "plans")
    check("a renamed column is an error", code == 6 and "units" in data["error"]["message"], data)
    with altered(lambda run: run.update(text=run["text"].replace("collected between", "gathered from"))):
        code, data = offline(PAGES, "plans")
    check("unknown test dates are said", code == 0 and data["meta"]["tested_to"] is None and "test dates" in str(data["meta"]["warnings"]) and data["meta"]["latest_data"] == "2026-10", data["meta"])
    whole = PAGES["MBNZ-Report-29-October-2026.pdf"]
    code, data = offline({**PAGES, "MBNZ-Report-29-October-2026.pdf": whole[:len(whole) // 2]}, "plans")
    check("a cut-off report is an error", code == 6, data)
    code, data = offline({**PAGES, "MBNZ-Report-29-October-2026.pdf": support.SkillError(4, "network error: blocked")}, "plans")
    check("a block is reported", code == 4, data)
    code, data = offline({**PAGES, "/reports-from-measuring-broadband-new-zealand/": b"<h1>Measuring Broadband</h1>"}, "reports")
    check("an index without reports is an error", code == 6, data)
    with mock.patch.object(support, "today", lambda: date(2027, 9, 1)):
        code, data = offline(PAGES, "plans")
    check("an old report is flagged", "STALE" in str(data["meta"]["warnings"]), data["meta"])
    check("plain text", "Fibre Max | Fibre Areas | peak | 266 | 875 | 506 | 5" in text(PAGES, "plans"))

    items = Lexer(rb"<</A(x\(y\)\051)/B[1 0 R -2.5<4142>]/C#20D true>>").next()
    check("PDF syntax", items["A"] == b"x(y))" and items["B"] == [(1, 0), -2.5, b"AB"] and items["C D"] is True, items)
    check("PDF row filters", unpredict(b"\x02\x01\x02\x02\x01\x01\x01\x05\x01", {"Predictor": 12, "Columns": 2}) == b"\x01\x02\x02\x03\x05\x06", "")


if __name__ == "__main__":
    run()
