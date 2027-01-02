#!/usr/bin/env python3
"""Deterministic checks of the monthly tables, blanks, dashes and failures."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402
from offline import ask, check_failures, saved  # noqa: E402

PAGE = saved("page.html")  # the real 2026, 2025, 2020 and 2017 sections
SITE = {cli.URL: PAGE}


def check_fixtures():
    data = ask(SITE, "latest")
    assert [(x["month"], x["product"], x["packs"]) for x in data["results"]] == [
        ("2026-09", "cbd", 6242), ("2026-09", "thc", 27124), ("2026-09", "both", 2455)]
    assert data["meta"]["latest_data"] == "2026-09-30" and data["meta"]["page_updated"] == "2026-12-15" and "stale" not in data["meta"]
    assert ask(SITE, "months")["meta"]["listed"] == 144
    # 2026 misspells THC in its captions and 2020 does not. Both are THC.
    assert [x["packs"] for x in ask(SITE, "months", "--product", "THC", "--start", "2020-01", "--end", "2020-03")["results"]] == [9, None, 9]
    dash = ask(SITE, "months", "--product", "thc", "--start", "2020-02", "--end", "2020-02")["results"][0]
    assert dash["packs"] is None and dash["source_cell"] == "dash"
    blank = ask(SITE, "months", "--product", "cbd and thc", "--start", "2026-12")
    assert [(x["packs"], x["source_cell"]) for x in blank["results"]] == [(None, "blank")] and not blank["meta"]["partial"]
    assert "no figure (blank in the source)" in ask(SITE, "months", "--start", "2026-12", text=True)
    assert ask(SITE, "months", "--start", "2026-08")["results"][-1]["month"] == "2026-09"
    for words in (("latest", "--product", "hemp"), ("months", "--start", "2026"), ("months", "--start", "2026-13"), ("months", "--start", "2027-01"),
                  ("months", "--end", "2016-12"), ("months", "--start", "2026-02", "--end", "2026-01"), ("latest", "--start", "2026-01"), ()):
        ask(SITE, *words, code=2)

    # One odd cell or table costs only itself, and an unreadable newer month is never hidden.
    odd = {cli.URL: PAGE.replace(b"6242", b"6242*")}
    data = ask(odd, "latest")
    assert [x["product"] for x in data["results"]] == ["thc", "both"] and "2026-09 cbd" in data["meta"]["skipped_records"][0]
    late = ask(odd, "latest", "--product", "cbd", code=6)
    assert "6242*" in late["error"]["message"]
    assert not ask(odd, "months", "--start", "2025-01", "--end", "2025-12")["meta"]["partial"]
    odd = {cli.URL: PAGE.replace(b"containing cannabidiol as the primary", b"containing kava as the primary", 1)}
    data = ask(odd, "months", "--start", "2026-01")
    assert len(data["results"]) == 18 and data["meta"]["skipped"] == 1
    assert ask(odd, "months", "--start", "2025-01", "--end", "2025-12")["meta"]["total"] == 36
    assert ask({cli.URL: PAGE.replace(b"<td><p class=\"text-align-center\">5647</p></td>", b"", 1)}, "latest")["meta"]["partial"]
    # A relabelled year is still read, one with no year is named, and an odd update date is only left out.
    assert PAGE.count(b"2026</summary>") == 1 and PAGE.count(b"15 December 2026") == 1
    assert ask({cli.URL: PAGE.replace(b"2026</summary>", b"2026 (to September)</summary>")}, "latest")["results"][0]["month"] == "2026-09"
    data = ask({cli.URL: PAGE.replace(b"2026</summary>", b"This year</summary>")}, "latest")
    assert data["results"][0]["month"] == "2025-12" and "This year" in data["meta"]["skipped_records"][0]
    data = ask({cli.URL: PAGE.replace(b"15 December 2026", b"15 Dec 2026")}, "latest")
    assert data["meta"]["total"] == 3 and "page_updated" not in data["meta"]
    assert "STALE" in ask(SITE, "latest", now=cli.r.datetime(2027, 9, 1, tzinfo=cli.r.nztime.NZ))["meta"]["note"]
    check_failures(SITE, cli.URL, "latest")


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_fixtures()
        report["checks"].append("months, dashes, blanks, partial answers and failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
