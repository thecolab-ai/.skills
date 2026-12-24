#!/usr/bin/env python3
"""Offline checks for contribution tables, fields, dates, partial rows and errors."""
from datetime import datetime
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, check, fixture
from contract_test import run_contract_test


def tests():
    check()
    for args in (["--field", ""], ["--cluster", "5"], ["--table", "unknown"], ["--field", "unknown"],
                 ["--cluster", "1", "--field", "psychology"]):
        assert fixture(*args)["error"]["code"] == 2
    for page in ("", PAGE[:-10], PAGE.replace("</html>", '<a rel="next"></a></html>'),
                 PAGE.replace("EFTSL", "unit", 1), PAGE.replace("2027 maximum", "2026 maximum", 1),
                 PAGE.replace("before", "after"), PAGE.replace("<tbody>", "<tbody hidden>"),
                 PAGE.replace("</tr>", "", 2), PAGE.replace("15 Jul 2026", "15 Jul 2025"),
                 PAGE.replace("15 Jul 2026", "15 Jul 2027")):
        assert fixture(page=page)["error"]["code"] == 6
    assert "Stale" in fixture(now=datetime(2028, 1, 1))["meta"]["notice"]
    assert fixture(now=datetime(2025, 12, 31))["error"]["code"] == 6
    for old, new in (("$18,025", "$0"), ("$18,025", ""), ("$18,025", "$18,25"),
                     ("$18,025", "<del>$18,025</del>"), ("Law", "Law*"), ("cluster 1", "cluster X"),
                     ("<tr><th>Funding cluster 1", "<tr hidden><th>Funding cluster 1")):
        bad = fixture(page=PAGE.replace(old, new, 1))
        assert bad["meta"]["partial"] and bad["meta"]["skipped_count"] == 1
        assert bad["meta"]["skipped"][0]["position"] == 1 and len(bad["results"]) == 9
    copied = next(line for line in PAGE.splitlines() if "$18,025" in line)
    dup = fixture(page=PAGE.replace(copied, copied + copied.replace("$18,025", "$14,114")))
    assert dup["meta"]["skipped_count"] == 2 and dup["meta"]["returned"] == 9
    assert fixture(page=PAGE.replace(copied, ""))["error"]["code"] == 6
    clinical = next(line for line in PAGE.splitlines() if "Postgraduate Clinical Psychology" in line)
    for wrapper in ("<!--\n{}\n-->", '<tr style="visibility:hidden">{}</tr>', '<tr style="display : none">{}</tr>'):
        replacement = wrapper.format(clinical if wrapper.startswith("<!--") else clinical[4:-5])
        page = PAGE.replace(clinical, replacement, 1)
        result = fixture(page=page)
        assert result["meta"]["returned"] == 9
        assert result["meta"]["partial"] == (not wrapper.startswith("<!--"))
        assert fixture("--table", "standard", "--field", "Clinical", page=page)["error"]["code"] == 2
        assert fixture("--table", "grandfathered", "--field", "Clinical", page=page)["meta"]["returned"] == 1
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            data = cli.lookup(["--json"])
        assert data["error"]["code"] == code and data["results"] == []
        if exc.retry_after:
            assert data["error"]["retry_after"] == "20"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    tests()
    print("[PASS] StudyAssist fields, limits, partial tables, dates and transport errors")
    raise SystemExit(run_contract_test(ROOT))
