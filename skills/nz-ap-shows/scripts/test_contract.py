#!/usr/bin/env python3
"""Offline repository and RAS event contracts."""
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty_listing():
    from contextlib import redirect_stdout
    from io import StringIO
    from unittest.mock import patch
    import cli

    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty-month.json").read_text())
    url = cli.API + "?per_page=50&start_date=2001-01-01&end_date=2001-01-31&page=1"

    def run(reply, final=url, flags=("--json",)):
        response = json.dumps(reply).encode(), "application/json", final
        with (patch.object(cli.nzfetch, "fetch_bytes", return_value=response) as request,
              redirect_stdout(StringIO()) as out):
            code = cli.main(["2001-01", *flags])
        assert request.call_args.args[0] == url
        return code, out.getvalue()

    normalised = cli.API + "/?page=1&start_date=2001-01-01&end_date=2001-01-31&per_page=50"
    for final in (url, normalised):
        code, raw = run(empty, final)
        data = json.loads(raw)
        assert code == 0 and data["results"] == [] and "error" not in data
        assert data["meta"]["source_url"] == url and data["meta"]["retrieved_at"]
        assert "No shows listed" in raw
    code, text = run(empty, flags=())
    assert code == 0 and "No shows listed" in text
    for bad in (dict(empty, total=1), dict(empty, total_pages=1), dict(empty, total=False),
                dict(empty, rest_url=empty["rest_url"].replace("2001", "2002")),
                dict(empty, next_rest_url=url), dict(empty, error="maintenance"), dict(empty, message="offline"), {}):
        assert run(bad)[0] == 6
    for final in (cli.API, url.replace("2001", "2002"), url[:-1] + "2", url + "&page=1",
                  url.replace("/events?", "/other?")):
        assert run(empty, final)[0] == 6


def check_details():
    from unittest.mock import patch
    from smoke_test import cli, run
    from contextlib import redirect_stdout
    from io import StringIO

    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    base, = sample["events"]
    notice = dict(base, title="Example – NO SHOW IN 2027", url=cli.SITE + "/event/example/",
                  utc_start_date=base["start_date"], venue=dict(base["venue"], zip="0123"),
                  description="<p>NAIT National No: 123456</p>")
    bad = dict(base, title="Unknown dates", start_date=None)
    with patch.object(cli, "fetch", return_value=dict(sample, events=[notice, bad], total=2)) as fetch:
        for term in ("Derby Street", "A & P", "0123", "123456", "example-no show"):
            code, data = run("2027-01", "--search", term)
            assert code == 0 and data["meta"]["listed"] == 2 and data["meta"]["skipped"] == 1
            assert data["meta"]["skipped_names"] == ["Unknown dates"] and "Unknown dates" in data["meta"]["warning"]
            row, = data["results"]
            assert row["postcode"] == "0123" and row["nait_number"] == "123456"
            assert any("NO SHOW" in w for w in row["warnings"]) and any("UTC" in w for w in row["warnings"])
        assert run("2027-01", "--search", "Unknown dates")[0] == 6
        with redirect_stdout(StringIO()) as out:
            assert cli.main(["2027-01"]) == 0
        assert all(item in out.getvalue() for item in ("Postcode 0123", "NAIT National No. 123456", "Unknown dates"))
        hidden = dict(notice, venue=dict(notice["venue"], status="draft"),
                      description="NAIT National No: 1234567")
        fetch.return_value = dict(sample, events=[hidden])
        row, = run("2027-01")[1]["results"]
        assert row["postcode"] is None and row["nait_number"] is None
        assert run("2027-01", "--search", "0123")[0] == 2
        fetch.return_value = dict(sample, events=[None, base, dict(bad, status="draft")], total=3)
        data = run("2027-01")[1]
        assert data["meta"]["skipped_names"] == ["entry 1", "entry 3"]
        # A summer record can claim a fixed UTC+12 while the timestamps differ by 13 hours.
        for zone, utc, conflict in (("UTC+12", "2027-01-08 19:00:00", True),
                                    ("UTC+12", "2027-01-08 20:00:00", False),
                                    ("Pacific/Auckland", "2027-01-08 19:00:00", False),
                                    ("Pacific/Auckland", "2027-01-08 20:00:00", True)):
            event = dict(base, timezone=zone, utc_start_date=utc)
            fetch.return_value = dict(sample, events=[event])
            row, = run("2027-01")[1]["results"]
            assert row["start_date"] == "2027-01-09"
            assert any("UTC" in w for w in row["warnings"]) == conflict
        for description in ("<p>NAIT National No:</p><p>123456 visitors</p>",
                            "<!-- NAIT National No: 123456 -->", '<p title="NAIT National No: 123456">Unknown</p>',
                            "NAIT National No: 123456<br>NAIT National No: 654321"):
            fetch.return_value = dict(sample, events=[dict(base, description=description)])
            assert run("2027-01", "--search", "123456")[0] == 2
        fetch.return_value = dict(sample, events=[dict(notice, description="Event postponed")])
        warnings = run("2027-01")[1]["results"][0]["warnings"]
        assert any("NO SHOW" in w for w in warnings) and any("date change" in w for w in warnings)


def check_api_errors():
    from contextlib import redirect_stdout
    from io import StringIO
    from unittest.mock import patch
    import cli

    def response(url, **options):
        body = {"code": "rest_error", "message": "Service error", "data": {"status": status}}
        return json.dumps(body).encode(), "application/json", url

    for status, expected in ((429, 4), (403, 4), (503, 5), (400, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response), redirect_stdout(StringIO()) as out:
            assert cli.main(["2001-01", "--json"]) == expected, out.getvalue()
        assert json.loads(out.getvalue())["error"]["code"] == expected


if __name__ == "__main__":
    check_api_errors()
    check_details()
    check_empty_listing()
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
