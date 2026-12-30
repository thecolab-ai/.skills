#!/usr/bin/env python3
"""Check daily bus labels, counts and pagination."""
import json
from pathlib import Path
import cli

BODY = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text()


def responses(pages, redirect=lambda url: url):
    replies = iter(pages)

    def reply(url, **kwargs):
        return json.dumps(next(replies)).encode(), "application/json", redirect(url)

    return reply


def fixture():
    from unittest.mock import patch
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=responses(json.loads(BODY))):
        stamp, rows, skipped = cli.directory()
    assert not skipped
    assert stamp == "2026-12-21T01:59:10.075000Z" and len(rows) == 4
    assert rows[1]["schools"] == "Wyndham School, Tuturau Primary School"


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run(["--route", "D140308"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"] and all(row["route"] == "D140308" for row in result["results"])
    print("[PASS] live D140308 labels", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
