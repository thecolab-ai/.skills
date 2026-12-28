#!/usr/bin/env python3
"""Check an NDIA sample offline, then one live area when executed directly."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    data = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    raw = data["lga"].encode()
    html = "<html>" + data["html"] + "</html>"
    url, latest, _ = cli.resolve(html, "lga", date(2026, 12, 23))
    assert latest == date(2026, 9, 30) and url.endswith("4237/download?attachment")
    assert cli.read_rows(data["sa2"].encode(), "sa2")[0]["sa2_code"] == "801011001"
    for page, when in [(html, date(2026, 9, 1)), (html * 2, date(2026, 10, 1)), ("", date(2026, 10, 1))]:
        try:
            cli.resolve(page, "lga", when)
        except ValueError:
            continue
        raise AssertionError("Invalid listing accepted")
    with patch.object(cli, "resolve", return_value=(url, latest, len(raw))), \
            patch.object(cli, "read", side_effect=[html.encode(), raw]) as fetch:
        assert cli.run(["lga", "ACT - Other"])["results"][0]["participants"] == "<11"
        fetch.side_effect = [html.encode(), raw] * 2
        assert cli.run(["lga", "No such place"])["error"]["code"] == 2
        assert cli.run(["lga", "ACT", "--quarter", "1999-06-30"])["error"]["code"] == 2
        for bad in [raw[:-1], raw[:30], raw.replace(b"PrtcpntCnt", b"Unexpected"),
                    raw.replace(b"30SEP2026", b"30JUN2026"), raw.replace(b",WA,", b",NSW,"),
                    raw + raw.splitlines(True)[1]]:
            fetch.side_effect = [html.encode(), bad]
            assert cli.run(["lga", "ACT"])["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("429", retry_after="60")
        assert cli.run(["lga", "ACT"])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.run(["lga", "ACT"])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("offline")
        assert cli.run(["lga", "ACT"])["error"]["code"] == 5


def main():
    check_fixtures()
    print("[PASS] fixture participant geographies and privacy bands")
    result = cli.run(["sa2", "801011002"])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] network error", result["error"]["message"])
        return
    assert "error" not in result, result.get("error")
    row, = result["results"]
    assert row["sa2_code"] == "801011002"
    print("[PASS] live participant SA2", row)


if __name__ == "__main__":
    main()
