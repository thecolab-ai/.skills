#!/usr/bin/env python3
"""Offline source and repository checks."""
from contextlib import redirect_stdout
import io
import json
from unittest import TestCase
from unittest.mock import patch

from smoke_test import PAGE, ROOT, cli, fixtures, invoke
from contract_test import audit_skill


def check_tables():
    extra = (ROOT / "tests/fixtures/higher.html").read_text(encoding="utf-8")
    page = PAGE.replace("Page last updated", extra + "Page last updated")
    args = ["--group", "higher"]
    with patch.object(cli, "fetch", return_value=page):
        code, result = invoke(*args)
        assert code == 0
        meta = result["meta"]
        assert meta["returned"] == meta["total_expected"] == 3 and not meta["partial"]
        assert "latest_data" not in meta and meta["page_updated"] == "2026-02-02"
        assert "No effective date" in meta["notice"] and "#otherrates" in meta["notice"]
        assert [r["maximum_aud"] for r in result["results"]] == ["$567.50", "$799.70", "$733.20"]
        assert invoke()[1]["meta"]["returned"] == 7
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0
        assert "undated" in out.getvalue() and "$799.70" in out.getvalue()
    hidden = page.replace(extra, extra.replace("<table ", "<div hidden><table ").replace("</table>", "</table></div>"))
    for bad in (PAGE, hidden, page.replace(extra, "<section hidden>" + extra + "</section>"),
                page.replace("Other rates", "Old rates"), page.replace("long term income support", ""),
                page.replace("<h3>When you’re studying an English language course</h3>",
                             "<p>Previous rule for an English language course</p>"),
                page.replace("English language course", ""), page.replace("payment</th>", "payment weekly</th>"),
                page.replace(extra, extra + extra), page.replace(extra, "<!--" + extra + "-->")):
        with patch.object(cli, "fetch", return_value=bad):
            assert invoke(*args)[0] == 6
    for broken in (page.replace("$567.50", "pending"),
                   page.replace("<td>$567.50", '<td hidden="hidden">$567.50')):
        with patch.object(cli, "fetch", return_value=broken):
            code, result = invoke(*args)
            assert code == 0 and result["meta"]["skipped_count"] == 1
            assert result["meta"]["missing"] == ["Single and live at your parent’s home"]
            assert len(result["results"]) == 2
    changed = PAGE.replace("parent’s home", "pārent's–home")
    with patch.object(cli, "fetch", return_value=changed):
        code, result = invoke()
        assert code == 0 and not result["meta"]["partial"]
        assert "pārent's–home" in result["results"][0]["condition"]
    for changed in ("−18", "1’8", "1⁸"):
        with patch.object(cli, "fetch", return_value=PAGE.replace("18 or older", changed + " or older")):
            code, result = invoke()
            assert code == 0 and result["meta"]["skipped_count"] == 2, changed


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "", url + "#top")):
        assert cli.fetch(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "", url.partition("?")[0])):
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


if __name__ == "__main__":
    check_redirects()
    check_tables()
    report = audit_skill(ROOT)
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
