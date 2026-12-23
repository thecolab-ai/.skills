#!/usr/bin/env python3
"""Check plan parser boundaries offline and the live EV page."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def run(plan="ev"):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([plan, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    rows = "".join(f"<tr><td>{label}</td><td>{price}</td></tr>" for label, price in sample["rows"])
    source = ("<title>Electric Vehicle Add On</title><table>" + " ".join(sample["periods"])
              + "</table><table><tr><th>Item</th><th>Price inc. GST</th></tr>" + rows
              + "</table>are effective at 1 July 2026. one kilowatt-hour (kWh)</html>")
    with patch.object(cli.nzfetch, "fetch_text") as fetch, patch.object(cli, "datetime") as clock:
        clock.now.return_value = datetime(2026, 7, 1)
        assert run("unknown")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = source
        code, data = run()
        assert not code and len(data["results"]) == data["meta"]["total"] == 5
        assert data["results"][3] == dict(charge="Overnight electricity charge", cents="20.0400", per="kWh")
        assert data["meta"]["daily_periods"]["Off Peak"] == "5am to 9am / 8pm to 10pm"
        assert "Standard home" in data["meta"]["warning"] and data["results"][0]["per"] == "day"
        assert run("a1")[0] == 6
        for day in (datetime(2026, 6, 30), datetime(2027, 7, 1)):
            clock.now.return_value = day
            assert run()[0] == 6
        clock.now.return_value = datetime(2027, 6, 30)
        assert run()[0] == 0
        for bad in ("", source[:-10], source.replace("inc.", "ex."), source.replace("20.0400", ""),
                    source.replace(rows, rows + rows), source.replace("per day", "per week"),
                    source.replace(" / 8pm to 10pm", ""), source.replace("Peak (", "Normal ("),
                    source.replace("</html>", '<a rel="next"></html>')):
            fetch.return_value = bad
            assert run()[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


def main():
    fixtures()
    print("[PASS] fixture time bands, charges, dates and errors")
    code, data = run()
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert len(data["results"]) == 5 and data["meta"]["daily_periods"]["Overnight"]
    print("[PASS] live EV plan", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
