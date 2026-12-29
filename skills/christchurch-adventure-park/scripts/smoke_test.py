#!/usr/bin/env python3
"""Exercise both park status pages."""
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
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    trails, park = [(root / f).read_text() for f in ("trails.html", "park.html")]
    with patch.object(cli.nzfetch, "fetch_text") as fetch:
        assert run("--name", " ")[0] == run("--number", "0")[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [trails.replace('alt="Closed"', 'alt="Open"', 1), park]
        code, result = run("--name", "puha", "--number", "26")
        assert code == 0 and result["meta"]["listed"] == 2 and result["meta"]["partial"]
        assert result["meta"]["park_labels"]["TRAILS"].startswith("Closed")
        row, = result["results"]
        assert row["name"] == "Pork & Pūhā" and row["grade"] == "Advanced Technical" and row["trail_label"] == "Open"
        fetch.side_effect = [trails, park]
        assert run("--grade", "hiking trail")[1]["results"][0]["number"] == 50
        for flag, value in (("--name", "missing"), ("--grade", "unknown"), ("--number", "20")):
            fetch.side_effect = [trails]
            assert run(flag, value)[0] == 2
        for bad in ("", trails[:-15], trails.replace("50", "26"), trails.replace("tract-status", "state"),
                    trails.replace("alt=", "title="), trails.replace("trail-information", "unknown"),
                    trails + '<a rel="next">', trails + "<a href='?p=2' class='next'>2</a>",
                    trails + '<a href="?p=2"><span>Next</span></a>'):
            fetch.side_effect = [bad]
            assert run()[0] == 6
        for bad in ("", park[:-8], park.replace("LIFT", "TRAILS"), park.replace("status danger", "info")):
            fetch.side_effect = [trails, bad]
            assert run()[0] == 6
        fetch.side_effect = [trails, cli.nzfetch.RateLimited("HTTP 429", retry_after="120")]
        code, result = run()
        assert code == 4 and result["error"]["retry_after"] == "120" and result["meta"]["source_url"] == cli.PARK
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture grades, conflicts, filters and failures")
    code, data = run()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["listed"] == len(data["results"]) > 0
        assert data["meta"]["park_labels"]["LIFT"]
        print("[PASS] live boards", data["meta"]["listed"])
