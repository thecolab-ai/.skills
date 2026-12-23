#!/usr/bin/env python3
"""Offline catalogue, series and selection tests."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import BODY, SKILL, fixture

URL = "https://data.nt.gov.au/dataset/ab/resource/cd/download/example.csv"


def invoke(*args, body=BODY, count=1, title="December 2023", url=URL, size=None, failure=None, code=0):
    item = dict(title="Current - NT Crime Statistics " + title, license_id="cc-by",
                name="current-nt-crime-statistics-" + title.lower().replace(" ", "-"),
                organization=dict(title="Example"),
                resources=[dict(format="CSV", url=url, size=len(body) if size is None else size)])
    catalogue = dict(success=True, result=dict(count=count, results=[item]))
    with patch.object(cli.nzfetch, "fetch_json", return_value=catalogue), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(body, "text/csv", URL), side_effect=failure
    ), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    result = invoke("--region", "darwin", "--month", "2023-12")
    assert result["meta"]["recorded_offences"] == 70 and result["meta"]["provisional"]
    assert result["meta"]["as_at"] == "2026-12-01"
    assert result["results"][0]["breakdown"][1]["dv_involvement"] == "Yes"
    more = b"".join(BODY.splitlines(keepends=True)[1:])
    series = BODY + b"".join(more.replace(b",2023,12,", f",2024,{m},".encode()) for m in range(1, 4))
    assert not invoke("--month", "2023-12", body=series, title="March 2024")["meta"]["provisional"]
    assert invoke("--month", "2024-01", body=series, title="March 2024")["meta"]["provisional"]
    for args in (("--region", "unknown"), ("--month", "2023-11"), ("--month", "2023-13"),
                 ("--category", "00"), ("--category", "11"), ("--page", "2")):
        invoke(*args, code=2)
    invoke(count=2, code=6)
    invoke(title="January 2024", code=6)
    invoke(url=URL.replace("download", "outside"), code=6)
    invoke(size=len(BODY) + 10, code=6)
    for bad in (b"", BODY + more, BODY.replace(b"Year", b"Added"), BODY.replace(b"Darwin", b"Other"),
                BODY.replace(b"2026", b"2099"), BODY.replace(b",46", b",-1"), BODY.replace(b",No,", b",-,"),
                b"\n".join(r for r in BODY.splitlines() if b"Darwin" not in r)):
        invoke(body=bad, code=6)
    invoke(failure=cli.nzfetch.Blocked("403"), code=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="20"), code=4)
    assert limited["error"]["retry_after"] == "20"


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(SKILL))
