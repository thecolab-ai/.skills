#!/usr/bin/env python3
"""Check Queensland directory search and contact retrieval."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as output:
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and cli.HOST in data["meta"]["source_url"]
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    page, contact = sample["page"], sample["matrix"]
    query = ("--council", "250")
    with patch.object(cli, "ENTRY_COUNT", 2), patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", return_value=page) as directory, \
            patch.object(cli.nzfetch, "fetch_json", return_value=sample) as details:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+10:00")
        for args in ((), ("--search", " "), ("--search", "unknown"), ("--council", "Council"),
                     ("--search", "Council", "--page", "2")):
            assert run(*args)[0] == 2
        code, result = run("--search", "council")
        assert code == 0 and result["meta"]["total_count"] == 2 and result["meta"]["paging_finished"]
        details.assert_not_called()
        code, result = run(*query)
        assert code == 0 and result["meta"]["latest_data"] == "2026-10-16"
        assert result["results"][0]["address_physical"] == "39 Kang Kang Road AURUKUN Queensland 4892"
        assert details.call_args.args[0] == cli.DETAIL + "250"
        details.return_value = dict(matrix=dict(contact, contact_email=""))
        assert run(*query)[1]["results"][0]["contact_email"] is None
        for bad in ({}, dict(contact, lga_code="1000"), dict(contact, name="Brisbane City Council"),
                    {k: v for k, v in contact.items() if k != "contact_phone"}):
            details.return_value = dict(matrix=bad)
            assert run(*query)[0] == 6
        details.return_value = sample
        for bad in ("", page.replace("2026", "2024"), page.replace("1000", "250"), page.split("</select>")[0]):
            directory.return_value = bad
            assert run(*query)[0] == 6
        directory.return_value = page
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            details.side_effect = error
            assert run(*query)[0] == expected
        directory.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"


def main():
    fixtures()
    print("[PASS] fixture directory, missing contact fields, mismatched records and stale pages")
    code, result = run("--council", "Brisbane")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0 and result["results"][0]["name"] == "Brisbane City Council"
    assert result["results"][0]["contact_phone"]
    print("[PASS] live council identity and general phone")


if __name__ == "__main__":
    main()
