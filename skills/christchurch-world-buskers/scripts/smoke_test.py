#!/usr/bin/env python3
"""Exercise the day timetable, counts and failures."""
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
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/day.html").read_text()
    day = "2027-01-21"
    with patch.object(cli, "fetch_page", return_value=sample) as fetch:
        assert run("2027-01-20")[0] == run(day, "--show", " ")[0] == 2
        fetch.assert_not_called()
        code, result = run(day, "--venue", "royal", "--show", "gala")
        assert code == 0 and result["meta"]["total"] == 1 and result["meta"]["day"] == day
        row, = result["results"]
        assert row["start"] == "2027-01-21T19:30:00+13:00" and row["name"] == "Festival Gala"
        assert row["venue"] == "Isaac Theatre Royal"
        assert run(day, "--venue", "missing")[0] == run(day, "--show", "unknown")[0] == 2
        assert run("2027-01-22")[0] == 6
        item = sample[sample.index("<li "):sample.index("</li>") + 5]
        double = sample.replace("</ul>", item + "</ul>").replace("1 show", "2 shows").replace(
            "1 performance matches", "2 performances match")
        for bad in ("", sample[:-12], sample.replace("1 show", "2 shows"), sample.replace(item, ""),
                    sample.replace("7.30 pm", "7.30 am"), sample.replace("T19", "T18"),
                    sample.replace('pressed="true"', 'pressed="false"'), sample.replace("/venue/", "/other/"),
                    sample.replace("Isaac Theatre Royal", ""), sample + '<a rel="next">', double):
            fetch.return_value = bad
            assert run(day)[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, data = run(day)
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(day)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(day)[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture timestamps, counts, links and failures")
    code, data = run("2027-01-31")
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["total"] == len(data["results"])
        print("[PASS] live timetable", data["meta"]["total"])
