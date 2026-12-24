#!/usr/bin/env python3
"""Check telemetry bins, site lookups and a live site directory."""
import csv
import io
import json
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def exercise_fixtures():
    data = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    info, sites, rows = data["info"], data["sites"], data["rows"]
    counts = ["counts", "10003"]

    def run(code, args=counts, sample=rows, directory=sites, error=None, today=datetime(2026, 12, 23), corrupt=False):
        text = io.StringIO()
        csv.writer(text).writerows(sample)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as archive:
            archive.writestr("TELEMETRYDATA_20261219.csv", text.getvalue())
        body = buf.getvalue() if not corrupt else b"bad"
        info["resources"][1]["size"] = len(body)
        output = io.StringIO()
        responses = [dict(success=True, result=r) for r in (info, directory)]
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
                patch.object(cli.nzfetch, "fetch_json", side_effect=error or responses), \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", "")):
            clock.now.return_value = today
            assert cli.main([*args, "--json"]) == code, output.getvalue()
        result = json.loads(output.getvalue())
        assert result["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not result["results"] and result["error"]["code"] == code
        return result

    assert run(0, ["sites", "hume"])["results"][0]["site"] == "10001"
    result = run(0)
    assert result["meta"]["latest_data"] == "2026-12-19" and result["meta"]["partial"]
    assert [r["heading"] for r in result["results"]] == ["Northeast", "Southwest"]
    assert all(r["vehicles"] == r["observed_quarter_hours"] == 1 for r in result["results"])
    dated = run(0, ["counts", "10001", "2026-12-19"])
    assert dated["results"][0]["vehicles_by_class"] == {"4bin: 1.Short": 3}
    for args in (["sites", "missing"], ["counts", "10041"], ["counts", "bad"], counts + ["2026-12-20"],
                 counts + ["2025-02-29"], counts + ["2026-11-15"]):
        run(2, args)
    for bad in ([], [rows[0][:-1], *rows[1:]], rows + rows[-1:], rows[:-1] + [rows[-1][:-1] + [""]]):
        run(6, sample=bad)
    run(6, directory=dict(sites, total=4))
    empty = run(0, ["sites"], directory=dict(sites, total=0, records=[]))
    assert empty["results"] == [] and "Traffic coverage is unknown" in empty["meta"]["warning"]
    run(6, ["sites"], directory=dict(sites, total=1, records=[]))
    assert run(0, directory=dict(sites, total=0, records=[]))["results"] == []
    quiet = run(0, sample=rows[:1])
    assert quiet["results"] == [] and "Traffic is unknown" in quiet["meta"]["warning"]
    december = info["resources"][1]
    link, december["url"] = december["url"], None
    run(6)
    december["url"] = link
    info["num_resources"] = 3
    run(6)
    del info["num_resources"]
    only = dict(info, resources=info["resources"][:1], num_resources=1)
    for reply, code in ((dict(success=True, result=only), 0),
                        (dict(success=True, result=dict(only, num_resources=None)), 6),
                        (dict(success=True, result=info, error="Service unavailable"), 6)):
        with patch.object(cli.nzfetch, "fetch_json", side_effect=[reply, dict(success=True, result=sites)]), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
            assert cli.main(counts) == code
        assert code or "No monthly archives are listed" in out.getvalue()
    run(6, corrupt=True)

    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    return run(0, today=datetime(2028, 2, 1))


if __name__ == "__main__":
    exercise_fixtures()
    try:
        result = cli.lookup(cli.argparse.Namespace(command="sites", search=None))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert len(result["results"]) == result["meta"]["listed_sites"] > 0
        print("[PASS] live telemetry sites", len(result["results"]))
