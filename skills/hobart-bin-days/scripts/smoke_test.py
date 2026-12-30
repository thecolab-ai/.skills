#!/usr/bin/env python3
"""Check Hobart collection dates and holiday exceptions."""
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
    layers = {"layers": [dict(id=i, name=label, editingInfo=dict(dataLastEditDate=1797752999461))
                         for i, label in enumerate(cli.LAYERS)]}
    query = ["--point", "147.316,-42.855"]
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_json") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-24T11:00:00+11:00")
        for args in ((), ("--point", "-42,147"), ("--point", "147,nan"), (*query, "--page", "2")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [layers, *sample]
        code, result = run(*query)
        assert code == 0 and result["meta"]["total_count"] == 3 and result["meta"]["paging_finished"]
        g, r, w = result["results"]
        assert g["listed_next"]["map_date"] == "2026-12-25" and "Saturday 26" in g["listed_next"]["exception"]
        assert r["week"] == 1 and w["week"] == 2
        assert r["listed_forward"]["map_date"] == "2027-01-15"
        assert "exception" not in r["listed_next"] and "exception" in w["listed_next"]
        clock.now.return_value = datetime.fromisoformat("2027-01-01T01:00:00+11:00")
        empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
        extra = dict(attributes=dict(sample[0]["features"][0]["attributes"], OBJECTID=13))
        fetch.side_effect = [layers, dict(features=[*sample[0]["features"], extra]), sample[1], empty]
        code, result = run(*query)
        assert code == 0 and result["meta"]["missing_layers"] == [cli.LAYERS[2]]
        assert result["meta"]["ambiguous_layers"] == [cli.LAYERS[0]]
        assert result["results"][0]["listed_next"]["relative_to_today"] == "past"
        assert result["results"][0]["listed_forward"]["relative_to_today"] == "today"
        fetch.side_effect = [layers, empty, empty, empty]
        assert run(*query)[0] == 0
        for bad in ({"error": {}}, {}, dict(features=[{}]), dict(sample[0], exceededTransferLimit=True),
                    dict(features=sample[0]["features"] * 2),
                    dict(features=[dict(attributes=dict(extra["attributes"], Collection_Day="Monday"))])):
            fetch.side_effect = [layers, bad, empty, empty]
            assert run(*query)[0] == 6
        clock.now.return_value = datetime.fromisoformat("2027-01-25T09:00:00+11:00")
        fetch.side_effect = [layers, *sample]
        assert "Stale" in run(*query)[1]["meta"]["warning"]
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad data"), 6)):
            fetch.side_effect = error
            assert run(*query)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"


def main():
    fixtures()
    print("[PASS] fixture holiday, past and today dates, boundary, missing and stale layers")
    code, result = run("--point", "147.327,-42.881")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0 and not result["meta"]["missing_layers"]
    print("[PASS] live three collection layers")


if __name__ == "__main__":
    main()
