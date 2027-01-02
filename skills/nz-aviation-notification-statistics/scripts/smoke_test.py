#!/usr/bin/env python3
"""Saved report pages in each layout TAIC has used (fonts and pictures removed), then one bounded live question."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

from harness import ask, check_envelope, check_failures, cli, live, load

LIST = "field_publication_type=6"
INDEX = load("list.html")


def page(name: str, published: str) -> bytes:
    return (f'<span class="screen-head__publication-label">Published on</span>\n<time class="x" datetime="{published}">x</time>'
            f'<a href="/sites/default/files/{name}.pdf">Annual Report</a>').encode()


SITE = {LIST: INDEX, "annual-report-2025-2026": page("ar2026", "2026-11-26"), "annual-report-2022-2023": page("ar2023", "2023-11-30"),
        "annual-report-2020-2021": page("ar2021", "2021-11-30"), "annual-report-2017-2018": page("ar2018", "2018-06-01"),
        **{f"ar{y}.pdf": load(f"{y}.pdf") for y in (2018, 2021, 2023, 2026)}}
DOWN = {f"annual-report-{y - 1}-{y}": cli.nzfetch.FetchError("timed out") for y in (2025, 2024, 2022, 2020, 2019, 2017)}


def check_fixture():
    code, data = ask("reports", replies=SITE)
    check_envelope(code, data)
    assert data["meta"]["count"] == 11 and [r["year"] for r in data["results"] if not r["counts_readable"]] == ["2015/16"]

    code, data = ask("year", replies=SITE)
    check_envelope(code, data)
    row = data["results"][0]
    assert len(data["results"]) == 1 and (row["year"], row["mode"], row["period_end"], row["published"]) == ("2025/26", "aviation", "2026-06-30", "2026-11-26")
    assert [row[m] for m in cli.figures.MEASURES] == [270, 18, 22, 7] and data["meta"]["latest_data"] == "2026-06-30"
    assert "not a count of all aviation incidents" in data["meta"]["scope"] and data["meta"]["warnings"] == []

    code, data = ask("year", "2025-26", "--mode", "all", replies=SITE)
    assert [(r["mode"], r["notifications_received"]) for r in data["results"]] == [("aviation", 270), ("rail", 234), ("maritime", 539), ("total", 1043)]
    code, data = ask("year", "2022/2023", "--mode", "all", replies=SITE)  # counts drawn over shapes
    assert [r["notifications_received"] for r in data["results"]] == [113, 214, 97, 424]
    code, data = ask("year", "2020/21", "--mode", "all", replies=SITE)  # counts in sentences
    assert [r["notifications_received"] for r in data["results"]] == [91, 199, 926, 1216] and "reports_published" not in data["results"][0]
    code, data = ask("year", "2017/18", replies=SITE)  # counts in a table, beside last year's
    row = data["results"][0]
    assert (row["notifications_received"], row["inquiries_opened"]) == (115, 5)
    assert row["published"] is None  # the page gives a date before the year ended

    code, data = ask("trend", "--from", "2016/17", replies={**SITE, **DOWN})
    check_envelope(code, data)
    assert code == 0 and data["meta"]["partial"] and data["meta"]["skipped_count"] == 6
    assert [r["year"] for r in data["results"]] == ["2025/26", "2022/23", "2020/21", "2017/18"] and "change in safety" in data["meta"]["warnings"][0]
    code, data = ask("trend", "--mode", "maritime", replies={**SITE, **DOWN})
    assert [r["year"] for r in data["results"]] == ["2025/26", "2022/23"] and any("not comparable" in w for w in data["meta"]["warnings"])

    for bad in (["year", "2026"], ["year", "2025/27"], ["year", "2030/31"], ["year", "2015/16"], ["trend", "--from", "2015/16"], ["year", "--mode", "road"]):
        code, data = ask(*bad, replies=SITE)
        assert code == 2, (bad, data)
        check_envelope(code, data)
    code, data = ask("year", "2015/16", replies=SITE)
    assert "only as a chart" in data["error"]["message"]

    assert "3.0 NZ" in cli.LICENCE
    assert "creativecommons.org/licenses/by/3.0/nz/" in (Path(__file__).resolve().parents[1] / "SKILL.md").read_text()
    code, data = ask("reports", replies={LIST: b'<output class="results-count"><b>0</b> of <b>0</b> results</output>'})
    assert code == 0 and data["results"] == [] and "latest_data" not in data["meta"]
    partial = INDEX.replace(b"/publications/annual-report-2024-2025", b"/other").replace(b"of <b>11", b"of <b>10")
    code, data = ask("trend", replies={**SITE, **DOWN, LIST: partial})
    assert code == 0 and any("2024/25" in s for s in data["meta"]["skipped"])
    seen = []
    code, data = ask("trend", replies={**SITE, **DOWN, "ar2026.pdf": cli.nzfetch.Blocked("challenge")}, seen=seen)
    assert code == 4 and len(seen) == 3
    code, data = ask("year", replies={**SITE, "annual-report-2025-2026": page("ar2026", "2026-13-31")})
    assert data["results"][0]["published"] is None

    read = cli.figures.read

    def off(data, year):
        found = read(data, year)
        found["counts"]["total"]["reports_published"] = 20
        return found

    with patch.object(cli.figures, "read", side_effect=off):
        code, data = ask("year", replies=SITE)
    assert code == 0 and "add to 19, but the report's total is 20" in data["meta"]["warnings"][0]
    for wrong in (load("2023.pdf"), load("2018.pdf"), b"%PDF-1.7 nothing"):  # another year's report, or a damaged one
        code, data = ask("year", replies={**SITE, "ar2026.pdf": wrong})
        assert code == 6, data
    code, data = ask("reports", replies={LIST: INDEX.replace(b"2025-2026</a>", b"Special</a>")})
    assert code == 6
    with patch.object(cli.runner, "date") as clock:
        clock.today.return_value = date(2028, 6, 1)
        code, data = ask("year", replies=SITE)
    assert "overdue" in data["meta"]["warnings"][0]
    check_failures(["reports"], LIST)
    check_failures(["year"], "ar2026.pdf", SITE)


def main():
    check_fixture()
    print("[PASS] fixture: figure, sentences, table, totals, partial trend, wrong report and failures")

    def check(data):
        row = data["results"][0]
        assert row["notifications_received"] == 167 and row["mode"] == "aviation"

    return live("aviation in 2024/25", ["year", "2024/25"], check)


if __name__ == "__main__":
    raise SystemExit(main())
