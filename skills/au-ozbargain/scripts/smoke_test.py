#!/usr/bin/env python3
"""Check offline parsing before probing the new-deals feed."""
from datetime import datetime
from pathlib import Path

import cli

XML = (Path(__file__).resolve().parents[1] / "tests/fixtures/deals.xml").read_text(encoding="utf-8")
NOW = datetime.fromisoformat("2026-12-23T10:30:00+00:00")


def fixtures():
    parsed = cli.parse_feed(XML, cli.FEEDS["new"], "", NOW)
    first, second = parsed["results"]
    assert parsed["meta"]["latest_data"] == "2026-12-23T21:14:17+11:00"
    assert first["flags"] == [{"type": "expired", "text": "out of stock"}]
    assert first["expiry"] == "2026-12-23T21:19:56+11:00"
    assert second["flags"] == [] and second["expiry"] is None
    assert second["title"] == "Example dock & cable" and second["votes_pos"] == 3
    assert cli.parse_feed(XML, cli.FEEDS["new"], "STAND", NOW)["results"] == [second]


def main():
    fixtures()
    print("[PASS] fixture deal timestamps, flags, counts and tag search")
    data = cli.read(["--feed", "new"])
    if "error" in data:
        error = data["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
            return 0
        print("[FAIL]", error["message"])
        return 1
    assert data["results"] and len(data["results"]) == data["meta"]["feed_count"]
    assert data["results"][0]["url"].startswith(cli.SITE + "/node/")
    print("[PASS] live new deals:", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
