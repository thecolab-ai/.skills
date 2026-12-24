#!/usr/bin/env python3
"""Check draw records and the public feed."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def check_fixture():
    from copy import deepcopy

    payload = json.loads((FIXTURES / "cash.json").read_text())
    records = payload["data"]["2116"]["results"]
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone(timedelta(hours=8))).date()
    # Exercise lookup without the OS timezone database or third-party tzdata.
    import os
    import subprocess
    import sys
    probe = """
import cli, json
from unittest.mock import patch
with open('../tests/fixtures/cash.json') as sample:
    with patch.object(cli.nzfetch, 'fetch_json', return_value=json.load(sample)):
        assert cli.lookup(['--game', 'cash-3'])['results']
"""
    subprocess.run([sys.executable, "-S", "-c", probe], cwd=Path(__file__).resolve().parent,
                   env=dict(os.environ, PYTHONTZPATH=""), check=True)
    args = ("--game", "cash-3")
    with patch.object(cli.nzfetch, "fetch_json", return_value=payload):
        assert invoke(*args)[1]["meta"]["possibly_stale"]
        records[0]["draw_date"] = now.isoformat()
        code, data = invoke(*args, "--draw", "420")
        assert not code and not data["meta"]["partial"]
        assert data["results"][0]["winning_numbers"] == ["0", "5", "5"]
        assert data["results"][0]["divisions"]["3"]["wa"] == 0
        assert invoke(*args, "--draw", "1")[0] == invoke("--game", "xyz")[0] == 2
        for changes in (dict(winning_numbers_display="5, 5"), dict(draw_date="2999-01-01"),
                        dict(divisions={}), dict(game=5127), dict(winning_numbers=None)):
            records.append(dict(records[0], draw_num=421, **changes))
            code, data = invoke(*args)
            assert not code and data["meta"]["partial"] and data["meta"]["returned"] == 1
            assert data["meta"]["skipped"] == ["row 2 draw 421"]
            assert invoke(*args, "--draw", "421")[0] == 6
            records.pop()
        records.append(deepcopy(records[0]))
        assert invoke(*args)[0] == 6
        records.pop()
        payload["next"] = "page2"
        assert invoke(*args)[0] == 6
        payload.clear()
        assert invoke(*args)[0] == 6
    example = {"game": 5132, "draw_date": now.isoformat(), "draw_num": 19,
               "divisions": {str(i): records[0]["divisions"]["1"] for i in range(1, 10)},
               "winning_numbers": {str(i): str(i) for i in range(1, 8)},
               "winning_numbers_display": "1, 2, 3, 4, 5, 6, 7",
               "supplementary_numbers": {"1": "1"}, "supplementary_numbers_display": "1"}
    window = {"title": "Powerball", "results": [example]}
    with patch.object(cli.nzfetch, "fetch_json", return_value={"data": {"5132": window}}):
        for first, second, date in (("9", "09", "2000-01-01"), ("00", "2", "2000-01-01"),
                                    ("1", "2", "20000101")):
            odd = deepcopy(example)
            odd.update(draw_date=date, draw_num=18)
            odd["winning_numbers"].update({"1": first, "2": second})
            odd["winning_numbers_display"] = ", ".join(odd["winning_numbers"].values())
            window["results"] = [example, odd]
            code, data = invoke("--game", "powerball")
            assert not code and data["meta"]["skipped"] == ["row 2 draw 18"]
            assert data["meta"]["latest_data"] == now.isoformat()
            assert data["results"][0]["powerball"] == "1"
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_json", side_effect=exc):
            code, data = invoke(*args)
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: filters, repeated digits, partial, stale and blocked responses")
    code, data = invoke("--game", "powerball")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    m = data["meta"]
    assert m["total"] == len(data["results"]) + m["skipped_count"]
    assert all(r["powerball"] and not r["supplementary_numbers"] for r in data["results"])
    print(f"[PASS] live: {m['returned']} draws, {m['skipped_count']} skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
