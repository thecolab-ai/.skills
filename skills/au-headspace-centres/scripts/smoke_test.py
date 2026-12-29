#!/usr/bin/env python3
"""Check directory completeness, outreach and postcode handling."""
import json
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    html = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["html"]
    with patch.object(cli, "MIN_ROWS", 2), patch.object(cli, "STATES", {"WA": "Western Australia"}), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(html.encode(), "text/html", cli.URL)) as fetch:
        data = cli.run(["--state", "wa"])
        assert data["meta"]["listed"] == 2 and data["meta"]["missing_postcodes"] == 1
        assert data["meta"]["latest_data"] is None
        row, = cli.run(["Newman"])["results"]
        assert row["centre"] == "Pilbara" and row["postcode"] is None
        assert cli.run(["--postcode", "6725"])["results"][0]["centre"] == "Broome"
        for args in (["missing"], [], ["--postcode", "810"], ["--state", "unknown"]):
            assert cli.run(args)["error"]["code"] == 2
        for bad in ("", html.replace("6725", "6726", 1), html.replace("item-heading", "renamed"),
                    html.replace("show-details-button", "other", 1), html + '<a rel="next">Next</a>',
                    html.replace("pilbara/", "broome/"), html[:-18]):
            fetch.return_value = (bad.encode(), "text/html", cli.URL)
            assert cli.run(["Broome"])["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("429", retry_after="60")
        assert cli.run(["Broome"])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.run(["Broome"])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.run(["Broome"])["error"]["code"] == 5


if __name__ == "__main__":
    check_fixtures()
    result = cli.run(["--state", "ACT"])
    assert "error" not in result, result.get("error")
    assert result["results"] and all(r["state"] == "ACT" for r in result["results"])
    print("PASS", result["meta"]["listed"], result["meta"]["matched"])
