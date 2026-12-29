#!/usr/bin/env python3
"""Check NSW league table dates and data."""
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
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    newest, july = sample
    page = (newest + july) * 2 + "</html>"
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+11:00")
        for args in (("--council", " "), ("--month", "2026-13"), ("--page", "2")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.return_value = (page.encode(), "text/html", cli.URL + "/other")
        assert run()[0] == 6
        fetch.return_value = (page.encode(), "text/html", cli.URL + "/")
        code, result = run("--council", "black")
        assert code == 0 and result["meta"]["latest_data"] == "2026-12-08"
        assert result["meta"]["snapshot_month"] == "2026-11"
        assert result["results"] == [dict(council="Blacktown", average_lodgement_days=6,
                                          average_assessment_days=112, average_rsda_assessment_referral_days=None)]
        code, result = run("--month", "2026-07")
        assert code == 0 and result["meta"]["total_count"] == 3 and result["meta"]["paging_finished"]
        assert result["results"][0]["average_assessment_days"] is None
        assert result["results"][2]["average_lodgement_days"] == 0
        assert result["results"][2]["average_assessment_days"] == 96
        assert run("--council", "unknown")[0] == run("--month", "2025-11")[0] == 2
        for bad in ("", page[:-8], page.replace(july, "", 1),
                    page.replace("Average assessment", "Median assessment"),
                    page.replace("December", "October"), page.replace("<td>", "<th>")):
            fetch.return_value = (bad.encode(), "text/html", cli.URL)
            assert run()[0] == 6
        fetch.return_value = (page.encode(), "text/html", cli.URL)
        clock.now.return_value = datetime.fromisoformat("2027-03-01T00:00:00+11:00")
        assert run()[0] == 0
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad HTML"), 6)):
            fetch.side_effect = error
            assert run()[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run()
        assert code == 4 and result["error"]["retry_after"] == "60"


def main():
    fixtures()
    print("[PASS] fixture duplicate snapshots, zero, blanks, stale and incomplete responses")
    code, result = run()
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0 and len(result["results"]) + result["meta"]["skipped_count"] == result["meta"]["council_count"]
    assert any(r["council"] == "Blacktown" for r in result["results"])
    print("[PASS] live complete council table")


if __name__ == "__main__":
    main()
