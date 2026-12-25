#!/usr/bin/env python3
"""Exercise schedule PDF text, date overrides and failures."""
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


def rejects(fn, *args):
    try:
        fn(*args)
    except (ValueError, IndexError):
        return
    raise AssertionError("Accepted damaged schedule")


def fixtures():
    block = (Path(__file__).resolve().parents[1] / "tests/fixtures/table.txt").read_bytes()
    assert cli.cells(block) == ["ROUND 1", "Auckland Hearts", "v", "Northern Brave (W)"]
    rejects(cli.cells, block.replace(b"(VENUE)", b"(TIME)"))
    rejects(cli.cells, block.replace(b"(v)Tj", b""))
    rejects(cli.pdf_tables, b"%PDF-1.5")
    rows = ["ROUND 10"]
    for i, label in enumerate(["", "Sun 24 Jan", "", "", "Mon 25 Jan", "Mon 25 Jan"]):
        if label:
            rows.append(label)
        rows.extend([f"Side {i}", "v", f"Other {i}", f"Ground {i // 2}, Town", "3.00pm" if i % 2 else "11.00am", "*"])
    matches = cli.group(rows.copy(), "ROUND 10", 6)
    assert matches[3]["start_nz"] == "2027-01-24T15:00:00+13:00"
    assert matches[4]["start_nz"] == "2027-01-25T11:00:00+13:00"
    rejects(cli.group, rows[:-1], "ROUND 10", 6)
    rejects(cli.group, ["Sun 24 Jan" if v == "Mon 25 Jan" and i > 30 else v for i, v in enumerate(rows)], "ROUND 10", 6)
    rejects(cli.match_day, "Tue 25 Jan")
    final = ["GRAND", "FINALS", "A", "v", "Winner of 2 v 3", "Park, Town", "12.30pm", "TV",
             "Sat 30 Jan", "B", "v", "Winner of 2 v 3", "Park, Town", "4.15pm", "TV"]
    assert cli.group(final, "GRAND", 2)[0]["start_nz"] == "2027-01-30T12:30:00+13:00"
    with patch.object(cli.nzfetch, "fetch_text", return_value="<html></html>") as fetch:
        for args in [("--round", "12"), ("--team", " "), ("--on", "2026-02-29")]:
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run()[0] == 6
        for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                          (cli.nzfetch.Blocked("HTTP 403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            assert run()[0] == code


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture text operators, dates and failures")
    code, data = run()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["listed"] == len(data["results"]) == 64
        print("[PASS] live NZC schedule", data["meta"]["listed"])
