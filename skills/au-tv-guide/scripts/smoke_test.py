#!/usr/bin/env python3
"""Check Perth XMLTV fields offline and a Sydney guide live."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import cli

SAMPLE = (Path(__file__).parents[1] / "tests/fixtures/perth.xml").read_bytes()
NOW = datetime(2026, 12, 24, 10, 15, tzinfo=timezone.utc)


def check_fixture():
    ids, shows, skipped = cli.schedule(cli.extract(SAMPLE), NOW)
    assert not skipped and len(ids) == 2 and len(shows["259107auepg.com.au"]) == 2
    assert shows["259107auepg.com.au"][1][2] == "SBS World News"
    assert not shows["415671auepg.com.au"]


def main():
    check_fixture()
    print("[PASS] fixture UTC listings and empty channel")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["Sydney", "--channel", "3", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data
    assert data["meta"]["returned"] == len(data["results"]) > 0
    assert all(r["channel"] == "3" and r["start"].startswith(data["meta"]["local_day"]) for r in data["results"])
    print("[PASS] live Sydney XMLTV channel day")


if __name__ == "__main__":
    main()
