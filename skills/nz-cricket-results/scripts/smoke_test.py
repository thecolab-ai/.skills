#!/usr/bin/env python3
"""Test Cricsheet results and archive integrity."""
import io
import json
import zipfile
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


INDEX = """archive contains 1 New Zealand matches of all types.
2026-12-21 - international - ODI - female - 1539525 - Bangladesh vs New Zealand
"""


def archive(body, index=INDEX):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("README.txt", index)
        if body:
            z.writestr("1539525.json", body)
    return buf.getvalue()


def fixtures():
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text()
    query = ["international", "female", "2026"]
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        assert run("bad", "male", "2026")[0] == run(*query, "--team", " ")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = (archive(sample), "", "")
        code, data = run(*query, "--team", "bangla")
        assert code == 0 and data["meta"]["archive_total"] == 1
        assert data["results"][0]["outcome"] == {"winner": "New Zealand", "by": {"wickets": 7}, "method": "D/L"}
        assert run(*query, "--team", "unknown")[0] == run("international", "female", "2012")[0] == 2
        for bad in (b"", archive(None), archive(sample)[:-12], archive(sample, INDEX.replace("1 New", "2 New")),
                    archive(sample.replace("ODI", "Test")), archive(sample.replace("wickets", "points")),
                    archive(sample.replace("Bangladesh", "India")), archive(sample[:-10])):
            fetch.return_value = (bad, "", "")
            assert run(*query)[0] == 6
        tied = json.loads(sample)
        tied["info"]["outcome"] = {"result": "tie", "eliminator": "Bangladesh"}
        fetch.return_value = (archive(json.dumps(tied)), "", "")
        assert run(*query)[1]["results"][0]["outcome"] == tied["info"]["outcome"]
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, data = run(*query)
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert run(*query)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(*query)[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture results, index, ZIP integrity and errors")
    code, data = run("smash", "female", "2026")
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["archive_total"] >= len(data["results"]) > 0
        assert any(r["match_id"] == "1499691" and r["outcome"]["winner"] == "Wellington"
                   for r in data["results"])
        print("[PASS] live Super Smash", data["meta"]["matches"])
