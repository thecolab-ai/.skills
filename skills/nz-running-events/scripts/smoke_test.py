#!/usr/bin/env python3
"""Test NZ Running dates and directory counts."""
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


def page(rows, count=2):
    block = {"@type": "ItemList", "numberOfItems": count}
    chunk = [1, '2d:{"events":' + json.dumps(rows) + '}']
    return (f'<html><link rel="canonical" href="{cli.URL}"/>'
            f'<script type="application/ld+json">{json.dumps(block)}</script>'
            f'<script>self.__next_f.push({json.dumps(chunk)})</script></html>')


def fixtures():
    from datetime import date
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    sample = page(rows)
    with patch.object(cli, "fetch_text", return_value=sample) as fetch, patch.object(cli, "datetime") as dt:
        dt.now.return_value.date.return_value = date(2027, 2, 14)
        for args in ((), ("--name", ""), ("--on", "2027-02-29"), ("--on", "2027-02-13")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        code, data = run("--city", "Taupo", "--on", "2027-02-14")
        assert code == 0 and data["meta"]["listed"] == 2 and data["meta"]["returned"] == 1
        assert data["results"][0]["races"] == ["14K", "23K"]
        row, = run("--name", "beach")[1]["results"]
        assert row["listing_status"] == "cancelled" and row["races"] is None
        for flag in ("--name", "--city"):
            assert run(flag, "missing")[0] == 2
        for bad in ("", sample[:-9], page(rows[:1], 1).replace("scheduled", "changed"), page(rows[:1]), page([], 1),
                    page(rows[:1] * 2), page(rows[:1], 1).replace("2027-02-14", "2027-02-12"),
                    sample.replace("startDate", "start"), sample.replace("Pacific/Auckland", "UTC"),
                    sample + '<a rel="next">Next</a>', sample.replace('</html>', '<a rel = next href="/p/2">Next</a></html>')):
            fetch.return_value = bad
            assert run("--name", "example")[0] == 6
        fetch.return_value = page([dict(rows[0], slug=str(i)) for i in range(11)], 11)
        assert run("--name", "example")[0] == 2
        fetch.return_value = sample
        dt.now.return_value.date.return_value = date(2027, 4, 25)
        assert run("--name", "example")[0] == 6
        for error, expected in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4),
                                (cli.nzfetch.Blocked("HTTP 403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = error
            assert run("--name", "trail")[0] == expected


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture calendar, filters and failures")
    try:
        page_text = cli.fetch_text(cli.URL)
    except cli.nzfetch.FetchError as exc:
        print("[SKIP]", exc)
    else:
        today = cli.datetime.now(cli.NZ).date().isoformat()
        items = cli.calendar(page_text)
        if not items:
            print("[PASS] live calendar lists no events")
            raise SystemExit(0)
        candidate = next(r for r in items if (r["end_date"] or r["start_date"]) >= today)
        with patch.object(cli, "fetch_text", return_value=page_text):
            code, data = run("--city", candidate["city"], "--on", max(today, candidate["start_date"]), "--name", candidate["name"])
            assert code == 0 and candidate in data["results"]
        print("[PASS] live calendar", len(items))
