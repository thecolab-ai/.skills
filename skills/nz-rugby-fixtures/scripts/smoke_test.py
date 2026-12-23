#!/usr/bin/env python3
"""Check rugby feed parsing offline before a bounded live request."""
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
    with patch.dict(cli.SEASONS, {("super", 2027): 3}), patch.object(cli.nzfetch, "fetch_json") as fetch:
        fetch.return_value = sample
        query = ["super", "2027", "--team", "east"]
        for bad in (["npc", "2027", "--team", "East"], ["super", "2027"], ["nrl", "2026", "--round", "0"]):
            assert run(*bad)[0] == 2
        fetch.assert_not_called()
        code, data = run(*query)
        assert not code and data["meta"]["feed_count"] == 3 and data["meta"]["matches"] == 2
        assert data["meta"]["source_url"].endswith("/feed/json/super-rugby-pacific-2027")
        first, second = data["results"]
        assert first["kickoff_nz"] == "2027-02-13T19:05:00+13:00" and first["home_score"] == 0
        assert second["kickoff_nz"] == "2027-05-02T02:15:00+12:00" and second["away_score"] is None
        assert run(*query, "--round", "2")[1]["results"] == [second]
        final = run("super", "2027", "--round", "3")[1]["results"][0]
        assert final["provisional"] and final["kickoff_nz"] is final["kickoff_utc"] is None
        assert run(*query, "--round", "9")[0] == run("super", "2027", "--team", "South")[0] == 2
        for bad in ([], sample[:-1], [sample[0], *sample[:2]], [*sample[:-1], {}], {"next": 2}):
            fetch.return_value = bad
            assert run(*query)[0] == 6
        for field, value in (("DateUtc", "2026-02-13 06:05:00Z"), ("HomeTeamScore", None),
                             ("Location", ""), ("RoundNumber", 0), ("AwayTeamScore", False)):
            fetch.return_value = [dict(sample[0], **{field: value}), *sample[1:]]
            assert run(*query)[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, data = run(*query)
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(*query)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(*query)[0] == 5


def main():
    fixtures()
    print("[PASS] fixture rugby rounds, team filters, NZ dates, scores, failures")
    code, data = run("super", "2027", "--team", "Blues")
    if code:
        print("[SKIP]" if code in (4, 5) else "[FAIL]", data["error"]["message"])
        return 0 if code in (4, 5) else 1
    assert data["results"] and all("Blues" in (r["home"], r["away"]) for r in data["results"])
    print("[PASS] live Blues fixtures", data["meta"]["matches"], "of", data["meta"]["feed_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
