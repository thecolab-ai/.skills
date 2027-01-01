#!/usr/bin/env python3
"""Offline home office table and CLI checks."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/rates.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, code=0, today=date(2026, 12, 23), suffix=""):
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", cli.URL + suffix)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        result = cli.lookup([*args, "--json"], today)
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.URL
    assert result.get("error", {}).get("code", 0) == code, result
    if code:
        assert result["results"] == []
    return result


def check_fixtures():
    run(suffix="/")
    run(suffix="/other", code=6)
    run(page=PAGE.replace("</html>", "<a rel = 'next'>Next</a></html>"), code=6)
    start = PAGE.index("<tr>", PAGE.index("<tbody>"))
    shortened = PAGE[:start] + PAGE[PAGE.index("</tr>", start) + len("</tr>"):]
    run(page=shortened, code=6)
    data = run()
    assert data["meta"]["latest_data"] == "2026-11-24" and data["meta"]["total"] == 6
    assert "mortgage interest" in data["meta"]["conditions"][1]
    assert data["results"][0]["nzd_per_square_metre"] == "57.30"
    assert run("--year", "2021")["results"][0]["tax_year"] == "2020-2021"
    assert run("--year", "2024")["results"][0]["nzd_per_square_metre"] == "53.10"
    general = data["meta"]["household_notes"]
    assert "GST" in general[0] and "not the principal" in general[1] and "invoices" in general[2]
    for year in ("2024-2025", "2024/25", "2024–25", "2024 — 2025", "2024‑25", "‘2024–25’"):
        assert run("--year", year)["results"] == data["results"][1:2]
    varied = PAGE.replace("Tax year", "“Tāx year”").replace("2025-2026", "2025—2026")
    assert run("--year", "2025–26", page=varied)["results"][0]["tax_year"] == "2025—2026"
    for broken, label, year in [
        (PAGE.replace("$57.30", "$"), "2025-2026", "2026"),
        (PAGE.replace("2021-2022", "unknown"), "unknown", "2022"),
        (PAGE.replace("<td>\n<p>$55.60 per square metre</p>\n</td>", ""), "2024-2025", "2025"),
    ]:
        partial = run(page=broken)
        assert partial["meta"]["skipped"] == 1 and partial["meta"]["skipped_rows"] == [label]
        assert partial["meta"]["total"] == 6 and len(partial["results"]) == 5
        assert run("--year", "2024", page=broken)["results"] == data["results"][2:3]
        assert label in run("--year", year, page=broken, code=6)["error"]["message"]
    no_label = run(page=PAGE.replace("2025-2026", ""))
    assert no_label["meta"]["latest_tax_year"] is None and no_label["meta"]["skipped_rows"] == ["row 1"]
    run(page=PAGE.replace("</table>", "</table><table></table>"), code=6)
    out = io.StringIO()
    bad = PAGE.replace("$57.30", "?")
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "", cli.URL)):
        assert cli.main([]) == 0
    assert "Skipped 1" in out.getvalue() and "2025-2026" in out.getvalue() and "principal" in out.getvalue()
    for bad in ("2027", "2020", "2024-2026", "2025/24", "2025–2025", "none", ""):
        run("--year", bad, code=2)
    run("--page", "2", code=2)
    for rel in ("nofollow NeXt", "prev", "alternate prev"):
        run(page=PAGE.replace("</html>", f'<a rel="{rel}" href="?page=2">More</a></html>'), code=6)
    run(page=PAGE.replace("</tbody>", ""), code=6)
    run(page=PAGE.replace("</tbody>", "<td>$9.99 per square metre</td></tbody>"), code=6)
    for year in ("2020", "2027"):
        error = run("--year", year, page=PAGE.replace("$44.75", "?"), code=2)["error"]
        assert "2021–2026" in error["message"]
    assert "480" in run(today=date(2028, 2, 1))["meta"]["warning"]
    for bad in ("", PAGE[:-10], PAGE.replace("registered for GST", "tax"), PAGE.replace("per square metre", "monthly"),
                PAGE.replace("2021-2022", "2022-2023"), PAGE.replace("Tax year", "Date"),
                PAGE.replace("other expenses", "extra expenses"), PAGE + '<a rel="next">'):
        run(page=bad, code=6)
    run(page=cli.nzfetch.FetchError("timeout"), code=5)
    run(page=cli.nzfetch.Blocked("challenge"), code=4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(page=limited, code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
