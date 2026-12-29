#!/usr/bin/env python3
"""Offline repository and Australian telco outage register contracts."""
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    import csv
    import io
    from unittest.mock import patch
    from smoke_test import run
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    stream = io.StringIO(newline="")
    csv.writer(stream).writerows([cli.HEADERS, json.loads(sample.read_text())["launtel"]])
    url = cli.SOURCES["launtel"][0]
    reply = (stream.getvalue().encode(), "text/csv", url + "/")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
        code, data = run("launtel", "Tést Place")
        assert not code and "shorter" in data["meta"]["warning"]
    from contextlib import redirect_stdout
    good = json.loads(sample.read_text())["launtel"]
    good[17] = "Example detail"
    bad = good.copy()
    bad[1], bad[3] = "#1011", "unknown"
    missing = good.copy()
    missing[1] = ""
    short = good[:-1]
    short[1] = "#1012"
    stream = io.StringIO(newline="")
    csv.writer(stream).writerows([cli.HEADERS, good, bad, missing, short])
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(stream.getvalue().encode(), "text/csv", url)):
        code, data = run("launtel", "Queensland")
        assert code == 0 and data["results"][0]["reference"] == "#1010"
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 3 and meta["total"] == 4
        assert meta["skipped_ids"] == ["#1011", "CSV line 4", "#1012"]
        code, data = run("launtel", "Tasmania")
        assert code == 6 and data["meta"]["skipped_count"] == 3
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["launtel", "QLD"]) == 0
        assert "#1011" in out.getvalue() and "Natural event or weather No" in out.getvalue()
        assert "Example detail" in out.getvalue()
    corrupt = stream.getvalue().encode().replace(b"unknown", b"\xff")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(corrupt, "text/csv", url)):
        assert run("launtel", "4000")[1]["meta"]["skipped_count"] == 3
    vodafone = dict(zip(cli.KEYS, json.loads(sample.read_text())["vodafone"]))
    assert cli.matches(vodafone, "2001–001")
    assert cli.matches(vodafone, "Northern Territory")
    assert not cli.matches(vodafone, "New South Wales")
    assert cli.matches(dict(vodafone, areas="Darwin Waterfront"), "Wā")
    assert not cli.matches(dict(vodafone, areas="Darwin Waterfront"), "WA")
    # A Queensland area name in the register starts with another state's name.
    point = good.copy()
    point[8] = "VICTORIA POINT"
    stream = io.StringIO(newline="")
    csv.writer(stream).writerows([cli.HEADERS, point])
    raw = stream.getvalue()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw.encode(), "text/csv", url)):
        code, result = run("launtel", "Victoria")
        assert code == 0 and result["results"][0]["states"] == "QLD"
        assert "VIC" in result["results"][0]["warnings"][0]
        assert run("launtel", "VIC")[0] == 2
        assert not run("launtel", "Queensland")[1]["results"][0]["warnings"]
    for footer in ("Page 2" + "," * 19, "Page 2,of 3", ",".join(cli.HEADERS).upper()):
        reply = ((raw + footer + "\r\n").encode(), "text/csv", url)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
            assert run("launtel", "4000")[0] == 6
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
