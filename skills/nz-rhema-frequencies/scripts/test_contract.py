#!/usr/bin/env python3
"""Offline directory, filtering and failure checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
RHEMA = (ROOT / "tests/fixtures/rhema.html").read_text(encoding="utf-8")
LIFE = (ROOT / "tests/fixtures/life.html").read_text(encoding="utf-8")


def invoke(code, response, *args):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = (response.encode(), "text/html", cli.STATIONS[args[0]][1])
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["source_url"] == cli.STATIONS[args[0]][1] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, RHEMA, "rhema", "--place", "whangarei")
    row, = data["results"]
    assert row["frequency"] == 621 and row["unit"] == "kHz" and row["place"] == "Whangārei"
    assert data["meta"]["total"] == 2 and "latest_data" not in data["meta"]
    radio, = invoke(0, RHEMA, "rhema", "--place", "Bay of Islands")["results"]
    assert radio["frequency"] == 99.9 and radio["unit"] == "MHz"
    data = invoke(0, LIFE, "life", "--region", "Canterbury")
    normal, low = data["results"]
    assert normal["dial_label"] == "94.1 FM" and not normal["marked_low_power"]
    assert low["frequency"] == 87.6 and low["marked_low_power"] and data["meta"]["total"] == 3
    assert invoke(0, LIFE, "life", "--place", "Christchurch")["results"] == [normal, low]


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    for name, page in (("life", LIFE), ("rhema", RHEMA)):
        invoke(2, page, name, "--place", "unknown")
        invoke(2, page, name, "--region", " ")
        invoke(2, page, name, "--place", "Whang")
        invoke(6, "", name)
        for old, new in (("</footer>", ""), (" FM", " kHz"), ("Whangārei", ""),
                         ("<footer>", '<footer><a rel="next">Next</a>')):
            invoke(6, page.replace(old, new), name)
    invoke(6, LIFE.replace("87.6 FM*", "94.1 FM"), "life")
    invoke(6, LIFE.replace("<!-- -->:", "-"), "life")
    invoke(6, RHEMA.replace("621 AM", "621 FM"), "rhema")
    invoke(6, RHEMA.replace("frequency-box", "box"), "rhema")
    invoke(4, cli.nzfetch.Blocked("403"), "life")
    invoke(5, cli.nzfetch.FetchError("unavailable"), "rhema")
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), "life")
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] AM and FM units, multiple entries, low power, place filters and failures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
