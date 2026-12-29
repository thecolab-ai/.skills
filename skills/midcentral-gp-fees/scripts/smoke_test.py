#!/usr/bin/env python3
"""Check offline price distinctions and the live directory."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/fees.html").read_text()


def sample(*args, page=PAGE):
    with patch.object(cli, "fetch", side_effect=[page]):
        return cli.lookup(args)


def fixtures():
    data = sample()
    assert data["meta"]["total"] == 2 and data["meta"]["paging_complete"]
    first, second = data["results"]
    assert not first["marked_enrolling"] and set(first["fees_nzd"].values()) == {"-"}
    assert second["marked_enrolling"] and second["url"].endswith("t%C4%81one%20health")
    assert list(second["fees_nzd"].values()) == ["$0.00", "$30.20", "$55.00", "$55.00", "$55.00", "$49.50"]
    assert sample("--find", "taONE")["results"] == [second]
    assert sample("--enrolling", "--find", "Horowhenua")["results"] == [second]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture fee bands, dashes and enrolment filter")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
        else:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
    else:
        assert data["results"] and data["meta"]["paging_complete"]
        print("[PASS] live practices", len(data["results"]), "skipped", data["meta"]["skipped"])
