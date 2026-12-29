#!/usr/bin/env python3
"""Check a trimmed map entry, then one live search."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def page(entries):
    payload = 'ab:{"returnPoints":' + json.dumps(entries) + ',"returnPointTypes":[]}'
    return "<html>" + "".join("<script>self.__next_f.push(" + json.dumps([1, chunk]) + ")</script>"
                             for chunk in (payload[:38], payload[38:])) + "</html>"


def response(entries, final=cli.URL):
    return page(entries).encode(), "text/html", final


def fixture():
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=response([SAMPLE])):
        data = cli.lookup(["--postcode", "2640"])
        row, = data["results"]
        assert row["name"] == "PCYC Albury" and row["voucher_redemption"] == "Woolworths"
        assert row["regular_hours"]["saturday"] == "7:00 am – 10:00 pm"
        assert data["meta"]["partial"] and row["regular_hours"]["sunday"] is None


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture fragmented point data and missing days")
    data = cli.lookup(["--search", "Albury"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert data["results"], data.get("error")
        assert all("albury" in (r["name"] + r["address"]).casefold() for r in data["results"])
        assert any(any(r["regular_hours"].values()) for r in data["results"])
        print("[PASS] live", data["meta"]["total"], "matches from", data["meta"]["source_total"])
