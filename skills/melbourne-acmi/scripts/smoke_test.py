#!/usr/bin/env python3
"""Verify programme badges and live listings."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())["page"]


def check_fixture():
    _, (first, second), stale, skipped = cli.parse(SAMPLE, cli.datetime(2026, 12, 23, tzinfo=cli.timezone.utc))
    assert not skipped
    assert first["title"] == "Lifelike" and first["schedule"][0] == "10am – 5pm"
    assert first["tags"] == ["World Premiere"]
    assert second["kind"] == "Film" and second["schedule"] == ["7pm", "Tue 19 Jan 2027"]
    assert second["tags"] == ["Free", "Free Preview Screening"]


def main():
    check_fixture()
    print("[PASS] fixture schedule and badges")
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
        return
    assert code == 0, data
    assert data["results"] and len(data["results"]) + data["meta"]["skipped_count"] == data["meta"]["listed"]
    assert all(r["title"] and r["url"] for r in data["results"])
    print("[PASS] live ACMI programme")


if __name__ == "__main__":
    main()
