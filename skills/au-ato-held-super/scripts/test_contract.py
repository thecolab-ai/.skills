#!/usr/bin/env python3
"""Offline repository and ATO-held super contracts."""
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_tables(page):
    from smoke_test import cli, patch, run
    from contextlib import redirect_stdout
    from datetime import datetime
    import io

    def lookup(*args, body=page):
        with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
                cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", cli.URL)):
            clock.now.return_value = datetime(2026, 12, 27)
            return run(*args)

    for year in ("latest", "2025/2026", "2025-26", "2025–26", "2025 — 26", "20２６", "20٢٦"):
        code, data = lookup(year)
        assert not code and data["meta"]["financial_year_end"] == "2026-06-30"
        assert data["results"][-1]["accounts_thousands"] == 7129
    for year in ("2024-26", "2025/2025", "2025/2126", "2026—25"):
        assert lookup(year)[0] == 2
    warning = lookup("2024")[1]["meta"]["warning"]
    assert "6,778" in warning and "6,776" in warning
    variant = page.replace("inactive &ndash; consolidated", "ināctive—‘consolidated’", 1)
    assert lookup("2026", body=variant)[1]["results"][8]["value_aud_millions"] == 42
    broken = page.replace("3,037", "")
    for bad in (broken, page.replace("3,037", "<span hidden>3,037</span>"),
                page.replace("3,037", '<span class="hidden">3,037</span>'),
                page.replace("3,037", "<s>3,037</s>"), page.replace("3,037", "3,03")):
        code, data = lookup("2026", body=bad)
        assert not code and data["meta"]["partial"] and data["meta"]["skipped"] == [cli.CATEGORIES[0]]
        assert data["meta"]["skipped_count"] == 1 and len(data["results"]) == 9
        assert data["results"][-1]["category"] == "Total"
    assert lookup("2025", body=broken)[1]["meta"]["returned"] == 10
    missing = "\n".join(line for line in page.splitlines() if "USM: deceased" not in line)
    assert lookup("2026", body=missing)[1]["meta"]["skipped"] == ["USM: deceased"]
    duplicate = page.replace("USM: deceased", "SHA: active", 1)
    assert lookup("2026", body=duplicate)[1]["meta"]["skipped"] == ["USM: deceased", "SHA: active"]
    assert lookup("2026", body=page.replace("<table>", "<table hidden>", 1))[0] == 6
    assert lookup("2026", body="<!--" + page + "-->")[0] == 6
    for link in ('<a href="?page=2" rel = "nofollow NEXT">2</a>', '<link rel=next href="?page=2">'):
        assert lookup("latest", body=page.replace("</html>", link + "</html>"))[0] == 6
    # A row group can start after the headers. Its visibility applies to every row.
    hidden = page.replace("</tr>", "</tr></tbody><tbody hidden>", 1)
    assert lookup("latest", body=hidden)[0] == 6
    unknown = page.replace("USM: deceased", "USM: Ūnknown")
    item = lookup("latest", body=unknown)[1]
    assert item["meta"]["partial"] and item["meta"]["returned"] == 9
    assert "Ūnknown" in str(item["meta"]["skipped"])

    code, data = lookup("2026", "--matching")
    assert not code and data["meta"]["tables"] == ["3c", "3e"] and data["meta"]["returned"] == 2
    assert [(r["category"], r["accounts_thousands"], r["value_aud_millions"]) for r in data["results"]] == [
        ("Matched USM", 4715, 5265), ("Unmatched USM", 2044, 1152)]
    assert "warning" not in lookup("2024", "--matching")[1]["meta"]
    assert lookup("2023", "--matching")[1]["results"][1]["value_aud_millions"] == 1191
    bad = page.replace("$5,265", "TBC")
    shifted = page.replace("<td> 4,715", "<th> 9,999 </th> <td> 4,715")
    assert lookup("latest", "--matching", body=shifted)[1]["results"] == data["results"][1:]
    item = lookup("latest", "--matching", body=bad)[1]
    assert item["results"] == data["results"][1:] and item["meta"]["skipped"] == ["Matched USM"]
    for change in (bad.replace("$1,152", "?"), page.replace("Table&nbsp;3c", "Table 99"),
                   page.replace("Value ($m)", "Value ($b)")):
        assert lookup("2026", "--matching", body=change)[0] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "text/html", cli.URL)), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 27)
        assert cli.main(["latest", "--matching"]) == 0
    assert "Tables 3c and 3e" in out.getvalue() and "Skipped | 1 | Matched USM" in out.getvalue()


if __name__ == "__main__":
    from smoke_test import cli, patch, run
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()
    check_tables(page)
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)):
        clock.now.return_value = cli.datetime(2028, 1, 1)
        assert "Stale" in run("2024")[1]["meta"]["warning"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL + "/archive")):
        assert run("2026")[0] == 6
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
