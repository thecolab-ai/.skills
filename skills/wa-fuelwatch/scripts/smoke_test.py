#!/usr/bin/env python3
"""Exercise the RSS fixture before one bounded live query."""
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
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/broome.xml").read_text()
    with patch.object(cli, "datetime") as clock, patch.object(cli.nzfetch, "fetch_text") as fetch:
        clock.now.return_value = datetime(2026, 12, 23, 12, tzinfo=cli.AWST)
        fetch.return_value = sample
        for args in (("",), ("Broome", "--fuel", "bad"), ("Broome", "--day", "later")):
            assert run(*args)[0] == 2
        assert run("Broome", "--day", "tomorrow")[0] == 5
        fetch.assert_not_called()
        query = ["Broome", "--fuel", "diesel", "--day", "yesterday"]
        code, data = run(*query)
        assert code == 0 and data["meta"]["feed_count"] == 2
        assert data["meta"]["latest_data"] == "2026-12-22"
        assert "Product=4&Suburb=Broome&Day=yesterday&Surrounding=yes" in fetch.call_args.args[0]
        first, second = data["results"]
        assert first["cents_per_litre"] == 263.9 and first["suburb"] == "MINYIRR"
        assert "charges" in first["restrictions"] and second["restrictions"] == ""
        assert run(*query, "--exact")[0] == 6
        assert run("Broome")[0] == 6
        assert run("Unknown")[0] == 6
        fetch.return_value = sample[:sample.index("<item>")] + "</channel></rss>"
        assert run(*query)[0] == 2
        for bad in (sample[:-10], "<html/>", sample.replace("263.9", "NaN"),
                    sample.replace("price>", "cost>"), sample.replace("restrictions>", "notes>"),
                    sample.replace("2026-12-22", "2026-12-21", 1)):
            fetch.return_value = bad
            assert run(*query)[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
        code, data = run(*query)
        assert code == 4 and data["error"]["retry_after"] == "15"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(*query)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(*query)[0] == 5


def main():
    fixtures()
    print("[PASS] fixture prices, restrictions, dates, input and failure handling")
    code, data = run("Perth")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"] and all(row["date"] == data["meta"]["latest_data"]
                                   and row["cents_per_litre"] > 0 for row in data["results"])
    print("[PASS] live Perth ULP", data["meta"]["latest_data"], data["meta"]["feed_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
