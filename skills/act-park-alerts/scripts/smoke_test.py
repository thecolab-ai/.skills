#!/usr/bin/env python3
"""Check notices with and without a separate date label, then the live count."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())["page"]


def check_fixture():
    rows, count, badge, skipped = cli.parse(SAMPLE)
    assert not skipped and badge == count == len(rows) == 2
    assert rows[0]["place"] == "Googong Foreshores" and "boat ramp" in rows[0]["text"]
    assert rows[0]["date_label"] == "24 December 2026 until 25 December 2026"
    assert rows[1]["date_label"] is None and "25 December" in rows[1]["text"]
    assert rows[1]["links"][0].endswith("/visit")


def main():
    check_fixture()
    print("[PASS] fixture date label and in-text date")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data
    assert len(data["results"]) + data["meta"]["skipped"] == data["meta"]["listed"] >= data["meta"]["place_cards"]
    if not data["meta"]["listed"]:
        assert "No notices listed" in data["meta"]["notice"]
    assert all(r["place"] and r["text"] for r in data["results"])
    print("[PASS] live Parks ACT notices")


if __name__ == "__main__":
    main()
