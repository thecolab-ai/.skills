#!/usr/bin/env python3
"""Check month and region selection and report integrity offline."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, check_fixture, workbook


def cases():
    check_fixture()
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", return_value=SAMPLE["page"]) as page, \
            patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (workbook(), "", "")
        clock.now.return_value = datetime(2026, 11, 30)
        assert cli.request([])["error"]["code"] == 6
        clock.now.return_value = datetime(2026, 12, 1)
        data = cli.request([])
        meta = data["meta"]
        assert meta["returned"] == 7 and meta["total"] == 35 and meta["paging_complete"]
        assert not meta["stale"] and data["results"][-1]["month_change_pct"] == 10
        clock.now.return_value = datetime(2027, 3, 5)
        data = cli.request(["--region", "VIC", "--month", "2026-08"])
        assert data["meta"]["stale"] and data["meta"]["returned"] == 1
        row, = data["results"]
        assert row["region"] == "Victoria" and row["ytd_prior_million_litres"] == 200
        for args in (["--page", "2"], ["--region", "unknown"], ["--month", "2026-12"],
                     ["--month", "2025-11"], ["--month", ""]):
            assert cli.request(args)["error"]["code"] == 2
        for bad in ("", SAMPLE["page"]*2, SAMPLE["page"].replace("2026-27", "2025-26"),
                    SAMPLE["page"].replace("November", "October")):
            page.return_value = bad
            assert cli.request([])["error"]["code"] == 6
        page.return_value = SAMPLE["page"]
        for body in (b"", workbook()[:-16], workbook(AC6="Litres"), workbook(T9="SA"),
                     workbook(BX20=None), workbook(Y10="25/26"), workbook(Y13="bad"),
                     workbook(O11=100), workbook(X20=560, Y20=0.12), workbook(X21=0),
                     workbook(BX19=1320, BV19=1200, BX20=3960, BV20=3600)):
            fetch.return_value = (body, "", "")
            assert cli.request([])["error"]["code"] == 6
        for error, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                            (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = error
            data = cli.request([])
            assert data["error"]["code"] == code and not data["results"]
            if error.retry_after:
                assert data["error"]["retry_after"] == "45"


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
