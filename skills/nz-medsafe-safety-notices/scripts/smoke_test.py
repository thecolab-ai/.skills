#!/usr/bin/env python3
"""Verify dated updates sharing a link and read the public index."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/index.html").read_text()


def sample(*args, page=PAGE):
    with patch.object(cli, "fetch_text", side_effect=[page]):
        return cli.lookup(args)


def fixtures():
    data = sample()
    assert data["meta"]["latest_data"] == "2024-12-03" and data["meta"]["paging_complete"]
    alert, update, first = data["results"]
    assert alert["topic"] == "Example & Company – model X"
    assert alert["url"] == "https://www.medsafe.govt.nz/hot/RecallActionNoticesNew/123.asp"
    assert first["url"] == update["url"] and first["url"].endswith("/Safety/Alerts/Sample%20.asp")
    assert first["date"] == "2024-02-29" and update["date"] == "2024-11-11"
    assert sample("--find", "SAMPLE notice", "--kind", "Monitoring")["results"] == [update, first]
    assert sample("--find", "device")["results"] == [alert]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture repeated links, NZ dates and topic filters")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
        else:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
    else:
        m = data["meta"]
        assert m["returned"] and m["index_age_days"] >= 0
        print("[PASS] live recent entries", m["returned"], "revised", m["index_revised"], "skipped", m["skipped"])
