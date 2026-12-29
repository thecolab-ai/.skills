#!/usr/bin/env python3
"""Compare a decision and its feed publication before one live film feed."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def check_fixture():
    (entry,), skipped = cli.feed(SAMPLE["feed"], "games")
    assert not skipped
    row = cli.record(SAMPLE["page"], entry["slug"])
    assert entry["published"].startswith("2026-11-07") and row["classification_date"] == "2026-11-06"
    assert row["consumer_advice"] == entry["consumer_advice"] == "Very mild violence, online interactivity"
    assert row["classification"] == "G" and entry["classification"] == "General"


def main():
    check_fixture()
    print("[PASS] fixture advice, publication and classification dates")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["films", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data
    if not data["results"]:
        assert "No decisions listed" in data["meta"]["notice"]
    assert len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["listed"]
    assert all(r["classification"] and r["published"] and r["slug"] for r in data["results"])
    print("[PASS] live film feed")


if __name__ == "__main__":
    main()
