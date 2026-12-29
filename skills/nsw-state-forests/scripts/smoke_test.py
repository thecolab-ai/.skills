#!/usr/bin/env python3
"""Verify forest directory icons and live listings."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())["page"]


def check_fixture():
    entry, = cli.parse(SAMPLE)
    assert entry["forest"] == "Armidale State Forest" and entry["includes"] == "Armidale Forest Park"
    assert "Walking track" in entry["highlighted"] and "2WD access" not in entry["highlighted"]


def main():
    check_fixture()
    print("[PASS] fixture highlighted and grey icons")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data
    assert len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["listed"] > 0
    assert all(r["forest"] and r["url"] for r in data["results"])
    print("[PASS] live NSW forest directory, skipped", data["meta"]["skipped"])


if __name__ == "__main__":
    main()
