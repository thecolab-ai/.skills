#!/usr/bin/env python3
"""Fixture checks on real pages of the 2026 annual report, then one bounded live check."""
from datetime import date
from unittest.mock import patch

from harness import call, cli, failures, fixture, live, offline, text
from report import Report

LINKS, REPORT = fixture("publications.html"), fixture("report.pdf")
PAGES = {"corporate-publications": LINKS, "annual-report-2026-accessible": REPORT}


def values(record):
    return {v["period"]: v["value"] for v in record["values"]}


def one(data, measure):
    found = [r for r in data["results"] if measure in r["measure"]]
    assert len(found) == 1, (measure, len(found))
    return found[0]


def check_offline():
    for page in (LINKS[:-40], LINKS.replace(b"</main>", b'<a href="?page=2" rel="next">Next</a></main>'),
                 LINKS.replace(b"Annual Report 2026</a>", b"Annual Report 2026 (PDF)</a>")):
        with offline({"": page}):
            assert call("reports")[0] == 6
    with offline(PAGES) as asked, patch.object(cli, "now", lambda: date(2026, 12, 30)):
        code, data = call("list")
        assert code == 0 and not data["meta"]["partial"], data["meta"].get("skipped")
        assert [sum(r["topic"] == t for r in data["results"]) for t in cli.TOPICS] == [30, 18, 4, 6]
        assert values(one(data, "Restricted firearms")) == {"2024/25": "494", "2025/26": "121"}
        assert values(one(data, "Controlled weapons")) == {"2024/25": "623", "2025/26": "3,362"}
        assert values(one(data, "Average time taken")) == {"January – June 2025": "8.0 minutes", "2025/26": "8.5 minutes"}
        assert values(one(data, "b. Minimum score of papers"))["2025/26"] == "80% 3 or above 33% above 4"
        assert values(one(data, "Total revenue collected")) == {"2024/25": "$17.8 billion", "2025/26": "$18.6 billion"}
        assert one(data, "MDMA seized (litres)")["status"] == "2024/25 confirmed, 2025/26 preliminary"
        table = [r for r in data["results"] if r["topic"] == "travellers"]
        assert values(table[1])["2024/25"] == "132,943" and "In 2023/24" in table[1]["note"] and table[0]["note"] is None
        assert table[2]["id"] == "OC3.01" and len(values(table[2])) == 5 and table[2]["standard"] == "1–3%"
        assert data["meta"]["latest_data"] == "2026-06-30" and data["results"][0]["source_url"].endswith("#page=1")
        data = call("find", "OC1.03")[1]
        assert len(data["results"]) == 1 and values(data["results"][0]) == {"2024/25": "98.1%", "2025/26": "99.3%"} and data["results"][0]["standard"] == "98%"
        assert len(call("find", "OC3.07")[1]["results"]) == 3  # the report uses some ids twice
        code, data = call("find", "unicorns")
        assert code == 0 and data["results"] == [] and "covers more" in data["meta"]["note"]
        assert "PDF page" in text("list", "--topic", "trade")
        assert [r["year"] for r in call("reports")[1]["results"]][:2] == [2026, 2025]
        asked.clear()
        for bad in (("find", "--", " "), ("find", "--", "a b"), ("list", "--topic", "ships")):
            assert call(*bad)[0] == 2 and not asked, bad
    columns = Report.columns
    with offline(PAGES), patch.object(cli, "now", lambda: date(2026, 12, 30)):
        with patch.object(Report, "columns", lambda self: ((n, t.replace("restricted firearms", "guns")) for n, t in columns(self))):
            code, data = call("find", "travellers")
            assert code == 0 and data["results"] and data["meta"]["partial"] and "firearms and weapons" in data["meta"]["skipped"][0]
        with patch.object(Report, "measures", lambda self: []):
            assert call("list")[0] == 6
    with offline(PAGES), patch.object(cli, "now", lambda: date(2028, 3, 1)):
        assert "newer annual report is due" in text("find", "firearms")
    with patch.object(cli, "now", lambda: date(2026, 12, 30)):
        for page, pdf in ((LINKS.replace(b"2026", b"2025"), REPORT), (LINKS, b"<html>sorry</html>"), (LINKS, REPORT[:9000]),
                          (b"<html>no reports</html>", REPORT)):
            with offline({"corporate-publications": page, "/media/": pdf}):
                assert call("list")[0] == 6
        failures("list")


def newest(data):
    record = one(data, "Restricted firearms")
    assert len(record["values"]) == 2 and all(v["value"].replace(",", "").isdigit() for v in record["values"])


def main():
    check_offline()
    print("[PASS] fixtures: measures, figures, tables, partial answers, wrong year and failures")
    return live([("newest report", ("find", "firearms"), newest)])


if __name__ == "__main__":
    raise SystemExit(main())
