#!/usr/bin/env python3
"""Exercise the MANA file format without redistributing index data."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text())["text"]
NOW = datetime(2025, 12, 14, 21, 20, tzinfo=timezone.utc)


def read(*args, payload=SAMPLE, final=None):
    if final is None:
        final = cli.ROOT + ("qua" if args[0] == "Quartz Range" else "awa") + "hplive.txt"
    reply = (payload.encode(), "text/plain", final) if isinstance(payload, str) else payload
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        return cli.run([*args, "--json"])


def fixtures():
    rows, meta = cli.parse(SAMPLE, NOW, 3)
    assert rows[-1]["h30"] == 0.25 and rows[0]["h30"] == 2
    assert rows[0]["time_nz"] == "2025-12-15T10:00:00+13:00"
    assert not meta["partial"] and meta["latest_data"] == "2025-12-14T21:00:00Z"
    assert cli.parse(SAMPLE, NOW + timedelta(hours=2), 1)[1]["stale"]
    assert cli.parse(SAMPLE, NOW, 4)[1]["partial"]
    assert cli.parse(SAMPLE, NOW - timedelta(minutes=25), 1)[0][0]["h30"] == 3
    for value in ("nan", "-1", "", "0", "999"):
        rows, meta = cli.parse(SAMPLE.replace("20:30\t3", "20:30\t" + value), NOW, 3)
        assert meta["partial"] and meta["skipped"][0]["line"] == 3
        assert meta["gaps"][0]["missing"] == 1 and len(rows) == 2
    result = read("Quartz Range", "--last", "2")
    assert result["meta"]["source_url"].endswith("/quahplive.txt")
    assert result["meta"]["short_file"] and result["meta"]["partial"]
    assert result["meta"]["returned"] == 2 and result["meta"]["station_code"] == "qua"


def hostile():
    for value, count in (("2", 1), ("3", 2)):
        rows, meta = cli.parse(SAMPLE + "2025/12/14\t21:00\t" + value, NOW, 3)
        assert meta["skipped_count"] == count and len(rows) == 4 - count
    for bad in ("", "Date\tTime", SAMPLE.replace("Time", "Time (NZST)"),
                SAMPLE.replace("2025/", "2999/"), "<html>Denied</html>"):
        assert read("awa", payload=bad)["error"]["code"] == 6
    for args in (["all"], ["aw"], ["bst", "--last", "0"], ["bst", "--last", "145"]):
        assert read(*args)["error"]["code"] == 2
    assert read("DON", payload=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert read("eyr", payload=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    limited = read("swa", payload=cli.nzfetch.RateLimited("429", retry_after="85"))
    assert limited["error"]["retry_after"] == "85"


def check_empty_listing():
    header = SAMPLE.splitlines()[0]
    for payload in (header, header + "\n", header + "\nunavailable"):
        assert read("awa", payload=payload)["error"]["code"] == 6
    assert read("awa", final=cli.ROOT + "swahplive.txt")["error"]["code"] == 6
    assert read("awa", final=cli.ROOT + "awahplive.txt/")["results"]


if __name__ == "__main__":
    check_empty_listing()
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
