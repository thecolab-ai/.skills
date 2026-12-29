#!/usr/bin/env python3
"""Check directory parsing and one live request."""
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html").read_text()


def check_fixture():
    items, skipped = cli.parse(SAMPLE)
    assert not skipped and len(items) == 2
    assert items[0]["item"] == "Example & lids"
    assert items[0]["paragraphs"] == [
        "Example bin", "First line.", "Second line.", "Exception one", "Exception two", "More"]
    assert items[0]["links"] == ["https://www.marlborough.govt.nz/more"]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture")
    try:
        items, skipped = cli.fetch()
        assert len(items) > 100
        print(f"[PASS] {len(items)} directory entries, {len(skipped)} warnings")
    except cli.nzfetch.FetchError as exc:
        print(f"[SKIP] network error: {exc}")
