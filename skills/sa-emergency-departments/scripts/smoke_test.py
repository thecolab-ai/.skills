#!/usr/bin/env python3
"""Check Adelaide hospital counts, offsets and stale snapshot handling."""
from datetime import datetime, timedelta
import json
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    data = json.loads((Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "ed.json").read_text())
    current = datetime.fromisoformat("2026-12-23T10:52:00+00:00")
    stamp, rows, skipped = cli.parse(data, current)
    assert not skipped
    assert stamp == "2026-12-23T21:00:00+10:30"
    assert len(rows) == 7 and rows[4]["average_wait_minutes"] == 133.67
    assert rows[0]["waiting_to_be_seen"] == 20
    assert cli.instant("2026-06-10T10:00:00", datetime.fromisoformat(
        "2026-06-10T00:31:00+00:00")).endswith("+09:30")
    for value in ("2026-12-23T15:00:00", "2026-12-23T23:00:00", "2026-04-05T02:30:00"):
        try:
            cli.instant(value, current)
        except ValueError:
            pass
        else:
            raise AssertionError("Unexpected timestamp accepted")
    board = [{"ID": "", "Message": ""}]
    overnight = [dict(r, DTM="2026-12-23T23:30:00") if r["HOSP_SHORT"] else r for r in data]
    with patch.object(cli, "fetch") as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        for minutes in (123, 60, 61, 360, 361):
            clock.now.return_value = datetime.fromisoformat("2026-12-23T13:00:00+00:00") + timedelta(minutes=minutes)
            fetch.side_effect = [board, overnight]
            doc = cli.run(["--hospital", "RAH"])
            if minutes > 360:
                assert doc["error"]["code"] == 6 and not doc["results"]
                continue
            assert len(doc["results"]) == 1, doc
            meta = doc["meta"]
            assert meta["latest_data"] == "2026-12-23T23:30:00+10:30"
            assert meta["age_minutes"] == minutes and meta["stale"] == (minutes > 60)
            assert ("current counts unknown" in meta["note"]) == (minutes > 60)
    with patch.object(cli, "fetch") as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = current
        fetch.side_effect = [board, [dict(data[0], AVG_WAIT="", WTBS="0")] + data[1:]]
        row = cli.run(["--hospital", "flinders"])["results"][0]
        assert row["waiting_to_be_seen"] == 0 and row["average_wait_minutes"] is None
        for field in ("WTBS", "CAP", "AVG_WAIT", "COM_TREAT"):
            damaged = [dict(data[0], **{field: "-"})] + data[1:]
            fetch.side_effect = [board, damaged]
            doc = cli.run(["--hospital", "RAH"])
            assert [r["code"] for r in doc["results"]] == ["RAH"], doc
            assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
            assert doc["meta"]["skipped"][0]["code"] == "FMC"
            fetch.side_effect = [board, damaged]
            assert len(cli.run([])["results"]) == 6
            fetch.side_effect = [board, damaged]
            assert cli.run(["--hospital", "FMC"])["error"]["code"] == 6
        fetch.side_effect = [board, [dict(data[0], WTBS="1")] + data]
        doc = cli.run([])
        assert len(doc["results"]) == 6 and doc["meta"]["skipped_count"] == 2
        for bad in ([], data[1:], data + data,
                    [dict(data[0], DTM="other")] + data[1:], [{"HOSP_SHORT": "FMC"}]):
            fetch.side_effect = [board, bad]
            assert cli.run([])["error"]["code"] == 6
        fetch.side_effect = [[{"ID": "1", "Message": "Delayed"}]]
        assert cli.run([])["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("429", retry_after="45")
        assert cli.run([])["error"]["retry_after"] == "45"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.run([])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.run([])["error"]["code"] == 5


if __name__ == "__main__":
    check_fixtures()
    print("[PASS] fixture roster, counts, overnight delays and stale warnings")
    live = cli.run(["--hospital", "Flinders"])
    assert "error" not in live, live.get("error")
    assert len(live["results"]) == 1 and live["meta"]["total"] == 7
    print("[PASS] live snapshot", live["meta"]["latest_data"], live["meta"]["total"], "hospitals")
