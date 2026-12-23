#!/usr/bin/env python3
"""Offline CLI and hostile schedule checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixture
from contract_test import audit_skill


def probe(expected, *args, data=None, failure=None, year=2027):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_json", return_value=data, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(year, 1, 1, tzinfo=cli.AEST)
        code = cli.main([*args, "--json"])
    result = json.loads(out.getvalue())
    assert code == expected, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    data = fixture()
    row = data["data"][0]
    found = probe(0, "--ship", "example 0", "--month", "2027-01", data=data)
    assert found["meta"]["total"] == 1 and found["meta"]["paging_complete"]
    assert found["results"][0]["departure"] == "2027-01-10T00:30+10:00"
    probe(2, "--month", "2027-00")
    probe(2, "--month", "2027-02", data=data)
    probe(2, "--ship", "example", data=data)
    probe(6, data=data, year=2028)
    for bad in ({"data": []}, {"data": [row, row]}, dict(data, next="page2"),
                {"data": [dict(row, **{"Arrival Time": "2560"})]},
                {"data": [dict(row, **{"Departure Date": "8/01/2027 12:00:00 AM"})]},
                {"data": [{k: v for k, v in row.items() if k != "Wharf"}]}):
        probe(6, data=bad)
    probe(4, failure=cli.nzfetch.Blocked("blocked"))
    limited = probe(4, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
