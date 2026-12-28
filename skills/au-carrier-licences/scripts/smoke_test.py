#!/usr/bin/env python3
"""Check ACMA counts, conditions and live lookup."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfoNotFoundError

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] in (cli.URL, cli.COUNTS) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    values = json.loads(sample.read_text())
    counts = ('<table><thead><tr><th>Status</th><th>Number (14 December 2020)</th></tr></thead><tbody>'
              '<tr><td>Active</td><td>2</td></tr><tr><td>Surrendered</td><td>1</td></tr>'
              '<tr><td>Cancelled</td><td>1</td></tr><tr><td>Total carrier licences granted</td>'
              '<td>4</td></tr></tbody></table></html>')
    header = "".join(f"<th>{c}</th>" for c in cli.COLUMNS)
    page = "".join(f"<table><thead><tr>{header}</tr></thead><tbody><tr>{v}</tr></tbody></table>"
                   for v in values) + "<div>Last updated: 15 December 2020</div></html>"
    with patch.object(cli, "fetch_page") as fetch:
        assert run(" ")[0] == 2
        with patch.object(cli, "ZoneInfo", side_effect=ZoneInfoNotFoundError("Australia/Sydney")):
            assert run("NBN")[0] == 3
        fetch.assert_not_called()
        fetch.side_effect = [counts, page]
        code, data = run("Nbn")
        assert not code and data["meta"]["total"] == 4 and data["meta"]["returned"] == 1
        assert data["meta"]["summary_source"]["latest_data"] == "2020-12-14"
        assert data["meta"]["latest_data"] == "2020-12-15" and "stale" in data["meta"]["warning"]
        row, = data["results"]
        assert row["number"] == "287" and "additional_conditions" in row["links"]
        fetch.side_effect = [counts, page] * 4
        assert run("467")[1]["results"][0]["granted"] is None
        assert run("146294199")[1]["results"][0]["licence_status"] == "Cancelled"
        assert run("Mobilcom")[1]["results"][0]["licence"] == "See note"
        assert run("unknown carrier")[0] == 2
        registration = "ABN 37 428 185 226 (former ABN 66 041 686 215)"
        multiple = page.replace(">287<", ">75<").replace("136 533 741", registration)
        for query in ("37428185226", "37 428 185 226", "66041686215", "66 041 686 215"):
            fetch.side_effect = [counts, multiple]
            code, data = run(query)
            assert not code and data["results"][0]["number"] == "75"
            assert data["results"][0]["registration"] == registration
        fetch.side_effect = [counts, multiple] * 3
        assert run("054365696")[1]["results"][0]["number"] == "3"
        assert run("428185226")[0] == 2
        assert run("3742818522666041686215")[0] == 2
        for bad in ("", page[:-10], page.replace("2020", "2099"), page.replace("Carrier name", "Other"),
                    page.replace(">313<", ">287<"), page.replace(">Cancelled<", ">Surrendered<"),
                    page.replace("data.gov.au", "example.com"),
                    page.split("</table>", 1)[1], page.replace("</html>", '<a rel="next"></html>')):
            fetch.side_effect = [counts, bad]
            assert run("NBN")[0] == 6
        fetch.side_effect = [counts.replace(">4<", ">5<")]
        assert run("NBN")[0] == 6
        fetch.side_effect = [counts, cli.nzfetch.RateLimited("HTTP 429", retry_after="60")]
        code, data = run("NBN")
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("NBN")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("NBN")[0] == 5


def main():
    fixtures()
    print("[PASS] fixture register, counts and errors")
    code, data = run("3")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"][0]["number"] == "3" and data["meta"]["counts"]["Active"]
    print("[PASS] live ACMA", data["meta"]["total"], data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
