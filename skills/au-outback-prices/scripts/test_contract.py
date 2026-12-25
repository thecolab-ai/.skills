#!/usr/bin/env python3
"""Offline tests for source discovery, PDF integrity, dates and errors."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture, sample, STREAM


def cases():
    check_fixture()
    url = cli.ROOT + "wp-content/uploads/2026/11/sample.pdf"
    page = f'<html><a target="_blank" href="{url}">Product List</a></html>'
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch, patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(sample(), None, url)) as download, patch.object(
            cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 10)
        assert cli.request(["123"])["error"]["code"] == 2
        fetch.assert_not_called()
        assert cli.request(["sample"])["error"]["code"] == 6  # production counts
        with patch.multiple(cli, EXPECTED_GROUPS=1, EXPECTED_PRODUCTS=2):
            assert cli.request(["4006381333931"])["meta"]["returned"] == 1
            assert cli.request(["missing"])["error"]["code"] == 2
            assert cli.request(["sample"])["meta"]["returned"] == 2
            for day, period, warning in (
                    (datetime(2026, 11, 30), "upcoming", "not yet effective"),
                    (datetime(2026, 12, 1), "current", cli.WARNING),
                    (datetime(2027, 1, 1), "previous", "Previous list"),
                    (datetime(2027, 1, 31), "previous", "Previous list")):
                clock.now.return_value = day
                response = cli.request(["sample"])
                assert len(response["results"]) == 2, response
                meta = response["meta"]
                assert meta["effective_date"] == "2026-12-01" and meta["list_period"] == period
                assert warning in meta["warning"]
            for day in (datetime(2026, 11, 23), datetime(2026, 11, 24)):
                clock.now.return_value = day
                assert cli.request(["sample"])["error"]["code"] == 6
            clock.now.return_value = datetime(2026, 11, 24)
            early = sample(STREAM.replace(b"25 ", b"22 ")).replace(b"%PDF-1.6", b"%PDF-1.4")
            download.return_value = (early, None, url)
            assert cli.request(["sample"])["meta"]["list_period"] == "upcoming"
            clock.now.return_value = datetime(2026, 11, 23)
            assert cli.request(["sample"])["error"]["code"] == 6
            clock.now.return_value = datetime(2026, 12, 10)
            for before, after in ((b"Effective 1 ", b"Effective 2 "),
                                  (b"December 2026", b"December 2025"), (b"November", b"April"),
                                  (b"INC. GST", b"EXC. GST"), (b"BARCODE", b"CODE"),
                                  (b"4006381333931", b"4006381333930"), (b"4006381333931", b"1234567890128"),
                                  (b"$2.30", b"2.30"), (b"2KG", b"\\001")):
                download.return_value = (sample(STREAM.replace(before, after)), None, url)
                response = cli.request(["sample"])
                assert response["error"]["code"] == 6 and not response["results"]
            for broken in (b"", sample()[:-10], sample().replace(b"/N 1/", b"/N 2/")):
                download.return_value = (broken, None, url)
                assert cli.request(["sample"])["error"]["code"] == 6
        fetch.return_value = page.replace(cli.ROOT, "/")
        assert cli.request(["sample"])["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
        error = cli.request(["sample"])["error"]
        assert error["code"] == 4 and error["retry_after"] == "15"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request(["sample"])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request(["sample"])["error"]["code"] == 5


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("pdf_integrity_dates_and_errors")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
