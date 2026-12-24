#!/usr/bin/env python3
"""Exercise the two embedded Stats NZ charts without network access."""
from datetime import datetime
import html
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


def wrap(obj):
    return '<div id="pageViewData" data-value="' + html.escape(json.dumps(obj)) + '"></div></html>'


def checks():
    topic, page = map(wrap, SAMPLE.values())
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.time, "sleep") as pause, \
            patch.object(cli.nzfetch, "fetch_text") as get:
        clock.now.return_value = datetime(2026, 12, 23)

        def query(*args, index=topic, release=page):
            get.side_effect = [index, release]
            return cli.lookup(["--json", *args])

        doc = query()
        assert len(doc["results"]) == doc["meta"]["total"] == 12 and not doc["meta"]["partial"]
        assert doc["meta"]["latest_data"] == "2026-Q1" and not doc["meta"]["stale"]
        pause.assert_called_once_with(10)
        assert doc["results"][0]["net_to_nz"] == -8444
        assert query("--quarter", "latest")["results"][2]["net_to_nz"] == 383
        result = query("--year-ended", "2026-Q1")["results"]
        assert [x["net_to_nz"] for x in result] == [-27777, -27692, -88]
        assert result[0]["nz_to_au"] == 47851 and result[0]["au_to_nz"] == 20074
        for args in [("--quarter", "2025-Q5"), ("--quarter", "2020-Q2"), ("--year-ended", "2025-Q4"),
                     ("--quarter", ""), ("--bad",)]:
            assert query(*args)["error"]["code"] == 2
        for broken in (page[:-7], page + '<a rel="next">', page.replace("Mar-2026", "Dec-2025"),
                       page.replace("Net migration (NZ citizens)", "Other"), page.replace("14021", "14,021"),
                       page.replace("provisional", "unknown"), page.replace("2026-12-10", "2026-12-11")):
            assert query(release=broken)["error"]["code"] == 6
        assert query(index=topic.replace("2026-12-10", "2027-01-01"))["error"]["code"] == 6
        for damage in ("", "np", "-1", "140210"):
            partial = query("--year-ended", "latest", release=page.replace("14021", damage))
            assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
            assert partial["meta"]["skipped"][0]["citizenship"] == "All"
            assert len(partial["results"]) == 2
        clock.now.return_value = datetime(2027, 3, 10)
        assert query()["meta"]["stale"]
        for error, code in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                            (cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4)]:
            e = query(release=error)["error"]
            assert e["code"] == code
            if error.retry_after:
                assert e["retry_after"] == "30"


if __name__ == "__main__":
    from cli import NZ, datetime
    assert datetime(2027, 1, 1, tzinfo=NZ).tzname() == "NZDT"
    assert datetime(2026, 7, 1, tzinfo=NZ).tzname() == "NZST"
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
