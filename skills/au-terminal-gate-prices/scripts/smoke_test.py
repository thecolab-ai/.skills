#!/usr/bin/env python3
"""Check both AIP tables offline before one live read."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/prices.html").read_text()
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_text") as fetch:
        clock.now.return_value = datetime(2026, 12, 24)
        fetch.return_value = sample
        assert run("--city", "Canberra")[0] == 2
        fetch.assert_not_called()
        code, data = run()
        assert code == 0 and data["meta"]["returned"] == 7
        assert data["meta"]["latest_data"] == "2026-12-23" and data["meta"]["gst_inclusive"]
        assert data["results"][-1] == dict(date="2026-12-23", city="Hobart",
                                           ulp_cents_per_litre=106.4, diesel_cents_per_litre=156.4)
        code, data = run("--city", "sydney", "--history")
        assert code == 0 and len(data["results"]) == 5
        assert data["results"][0]["ulp_cents_per_litre"] == 100.0
        assert data["results"][-1]["diesel_cents_per_litre"] == 150.4
        for bad in (sample.replace("inclusive", "exclusive"), sample.replace("Location", "Town"),
                    sample.replace("Sydney", "Darwin"), sample.replace("155.1", "n/a"),
                    sample.replace("155.1", "0.0"), sample.replace("<td>100.3</td>", ""),
                    sample.replace("Wednesday, 23rd", "Thursday, 24th", 1),
                    sample[:sample.index("Diesel")], sample[:-30], "<html/>"):
            fetch.return_value = bad
            assert run("--city", "Sydney")[0] == 6
        fetch.return_value = sample
        clock.now.return_value = datetime(2027, 1, 1)
        assert run()[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "20"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


def main():
    fixtures()
    print("[PASS] fixture prices, units, columns, city filter and failure paths")
    code, data = run()
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert {r["city"] for r in data["results"]} == set(cli.CITIES)
    assert all(r["date"] == data["meta"]["latest_data"] for r in data["results"])
    print("[PASS] live seven capital city prices", data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
