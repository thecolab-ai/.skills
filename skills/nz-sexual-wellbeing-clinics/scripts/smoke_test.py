#!/usr/bin/env python3
"""Check the clinic index and a published hours page."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
DIRECTORY = (FIXTURES / "directory.html").read_text()
CLINIC = (FIXTURES / "clinic.html").read_text()


def sample(*args, index=DIRECTORY, page=CLINIC, redirect=lambda url: url):
    pages = iter([index, page])

    def reply(url, **kwargs):
        data = next(pages)
        if isinstance(data, Exception):
            raise data
        return data.encode(), "text/html", redirect(url)

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
        return cli.lookup(args)


def fixtures():
    names = sample()
    assert [r["clinic"] for r in names["results"]] == ["Tāone", "Other Site"]
    data = sample("--clinic", "TAONE")
    meta = data["meta"]
    assert meta["paging_complete"] and not meta["partial"] and meta["updated_date"] is None
    assert meta["total"] == 3 and meta["address"] == "Example building, Demo Road"
    assert meta["alerts"][0]["summary"] == "Temporary closure at this site"
    first, monthly, special = data["results"]
    assert first["hours"] == "8:30am - 4:00pm" and monthly["day"] == "Third Friday of each month"
    assert special == dict(day="Tuesday 1 January", hours="Closed", section="Holiday hours")


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture directory, alert, monthly and holiday hours")
    data = cli.lookup(["--clinic", "Whangarei"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
        else:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
    else:
        meta = data["meta"]
        assert meta["returned"] and meta["total"] >= meta["returned"]
        print("[PASS] live entries", meta["returned"], "skipped", meta["skipped"])
