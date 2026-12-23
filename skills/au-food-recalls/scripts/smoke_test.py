#!/usr/bin/env python3
"""Check the two FSANZ page layouts offline and the latest index live."""
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def check_fixtures():
    page = (FIXTURES / "index.html").read_text(encoding="utf-8")
    notice = (FIXTURES / "notice.html").read_text(encoding="utf-8")
    rows, total = cli.parse_page(page, 0)
    row = rows[0]
    assert total == 2 and row["published"] == "2026-11-25"
    assert row["reason"] == "Labelling" and row["locations"] == ["NSW", "QLD"]
    detail = cli.parse_notice(notice, row["slug"])
    assert detail["product"] == row["product"] and detail["published"] == row["published"]
    assert "Batch Code: B2" in detail["notice_text"]
    second = page.replace("1–1", "2–2").replace("coca-cola-zero", "second")
    with patch.object(cli, "fetch", side_effect=[page, second]):
        result = cli.run(["search", "labelling", "--pages", "2"])
        assert result["meta"]["paging_complete"] and result["meta"]["matches"] == 2
    with patch.object(cli, "fetch", return_value=page.replace("2026", "2006")):
        result = cli.run(["search", "missing"])
        assert not result["results"] and result["meta"]["warning"]
        assert not result["meta"]["paging_complete"] and "unknown" in result["meta"]["freshness"]
    for bad in ("", page[:-10], page.replace("__date", "__when"), page.replace("1–1", "1–2")):
        with patch.object(cli, "fetch", return_value=bad):
            assert cli.run(["search"])["error"]["code"] == 6
    with patch.object(cli, "fetch", return_value=notice.replace("Problem", "Changed")):
        assert cli.run(["notice", row["slug"]])["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4),
                      (cli.nzfetch.RateLimited("429", retry_after="15"), 4),
                      (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli, "fetch", side_effect=exc):
            failure = cli.run(["search"])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "15"


def main():
    check_fixtures()
    print("[PASS] fixture: FSANZ cards, notice, paging and failures")
    result = cli.run(["search"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    assert result["results"] and result["meta"]["latest_data"]
    assert result["results"][0]["url"].startswith(cli.INDEX + "/")
    print("[PASS] live FSANZ listing", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
