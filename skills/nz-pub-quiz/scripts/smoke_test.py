#!/usr/bin/env python3
"""Exercise the quiz directory."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    page, rows = sample["index"], sample["rows"]
    region = ("--region", "Auckland")
    with patch.object(cli, "fetch_text", return_value=page) as index, \
            patch.object(cli, "fetch_json", return_value=rows) as feed:
        assert run("--regions", "--search", "X")[0] == 2 and run(*region, "--day", "tu")[0] == 2
        index.assert_not_called()
        assert run("--regions")[1]["results"][0]["region"] == "Auckland"
        assert run("--region", "Unknown")[0] == 2
        feed.assert_not_called()
        code, data = run(*region, "--day", "wednesday")
        assert code == 0 and data["meta"]["listed"] == 3 and data["meta"]["latest_data"] is None
        row, = data["results"]
        assert row["days"] == ["Tuesday", "Wednesday"] and row["schedule"] == rows[1]["Datetime"]
        selected, = run(*region, "--search", "Birkenhead", "--day", "Tuesday")[1]["results"]
        assert selected["schedule"] == rows[2]["Datetime"]
        assert run(*region, "--search", "shortland")[1]["results"][0]["venue"] == "The Alcott"
        assert run(*region, "--day", "Saturday")[0] == 2 and run(*region, "--search", "absent")[0] == 2
        for bad in ("", page[:-10], page + page, page.replace("sky.co.nz", "other.invalid"),
                    page.replace("</html>", '<a rel="next"></a></html>')):
            index.return_value = bad
            assert run(*region)[0] == 6
        index.return_value = page
        for bad in (None, {"next": 2}, [{}], [dict(rows[0], Name="")], [dict(rows[0], Datetime="Tuesday")],
                    [dict(rows[0], Datetime="Fridays, 77pm")], [dict(rows[0], Day="Monday")]):
            feed.return_value = bad
            assert run(*region)[0] == 6
        feed.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        assert run(*region)[0] == 4
        index.side_effect = cli.nzfetch.Blocked("challenge")
        assert run(*region)[0] == 4
        index.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(*region)[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture region, multi-day and monthly schedules, errors")
    code, data = run("--region", "Otago")
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["listed"] == len(data["results"])
        print("[PASS] live Otago listings", data["meta"]["listed"])
