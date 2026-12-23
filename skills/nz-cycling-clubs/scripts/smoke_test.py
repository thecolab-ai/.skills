#!/usr/bin/env python3
"""Exercise the club directory fixture, then each discipline once."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/clubs.html").read_text()
    with patch.object(cli, "datetime") as clock, patch.object(cli.nzfetch, "fetch_text") as fetch:
        clock.now.return_value.year = 2027
        fetch.return_value = sample
        assert run("bad")[0] == run("mtb", "--name", " ")[0] == 2
        fetch.assert_not_called()
        code, data = run("rtx")
        assert code == 0 and data["meta"]["listed"] == 2 and data["meta"]["latest_data"] == "2027"
        first, second = data["results"]
        assert first["name"] == "FMWC Società Sportiva" and first["club_url"] is None
        assert second["region"] == "NORTHLAND" and cli.urlsplit(second["club_url"]).hostname == "www.marsdenwheelers.co.nz"
        assert run("rtx", "--region", "north", "--name", "Whangarei")[1]["results"] == [second]
        assert run("rtx", "--region", "unknown")[0] == run("rtx", "--name", "not a club")[0] == 2
        clock.now.return_value.year = 2028
        assert "Historical" in run("rtx")[1]["meta"]["warning"]
        assert run("mtb")[0] == 6
        for bad in ("", sample[:-9], sample.replace("NORTHLAND", "AUCKLAND"),
                    sample.replace("2027", "2026"), sample.replace("item-title", "name", 1),
                    sample.replace("item-link", "link", 1), sample.replace("https:", "other:"),
                    sample.replace("</html>", '<a rel="next">Next</a></html>')):
            fetch.return_value = bad
            assert run("rtx")[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, data = run("rtx")
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("rtx")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("rtx")[0] == 5


def main():
    fixtures()
    print("[PASS] fixture region boundaries, links, search, edition and errors")
    for discipline in ("mtb", "rtx"):
        code, data = run(discipline)
        if code:
            if code in (4, 5):
                print("[SKIP]", data["error"]["message"])
                continue
            print("[FAIL]", data["error"]["message"])
            return 1
        assert len(data["results"]) == data["meta"]["listed"] > 0
        assert all(r["region"] in cli.REGIONS[discipline] and r["name"] for r in data["results"])
        print("[PASS] live", discipline, data["meta"]["listed"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
