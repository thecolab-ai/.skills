#!/usr/bin/env python3
"""Exercise the Kāpiti sports grounds board."""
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


def sample_board():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    page = ("""<main>2.30pm on business days, no sports ground closure notifications over the summer.
    For weekend closures. 1 April–30 September 1 October–31 March
    {notice}<div class="statusbox-content"></div>
    <select name="sportsGround">{option}</select>
    <div>{stamp}{park}{field}</div></main></html>""").format(**sample)
    return sample, page


def fixtures():
    from datetime import datetime
    sample, page = sample_board()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.BOARD)) as fetch, \
            patch.object(cli, "datetime") as clock:
        clock.now.return_value = datetime(2026, 12, 18, tzinfo=cli.NZ)
        clock.strptime = datetime.strptime
        assert run("--label", "maybe")[0] == 2 and run("--place", " ")[0] == 2
        fetch.assert_not_called()
        code, data = run("--place", "paekakariki", "--field", "sport", "--label", "Closed")
        row, = data["results"]
        assert code == 0 and row["suburb"] == "Paekākāriki" and row["published_label"] == "Closed"
        assert data["meta"]["latest_data"] == "2026-12-17T09:13:00+13:00"
        assert "Stale" in data["meta"]["warning"] and len(data["meta"]["page_notice_headings"]) == 1
        assert run("--label", "open")[0] == 2 and run("--place", "other")[0] == 2
        assert run("--field", "missing")[0] == 2
        clock.now.return_value = datetime(2026, 12, 17, 16, tzinfo=cli.NZ)
        assert "Stale" not in run()[1]["meta"]["warning"]
        commented = page.replace(sample["field"], "<!--" + sample["field"] + "-->")
        for bad in ("", page[:-9], commented, page + "<link rel = 'next'>", page + '<a rel="next">',
                    page.replace("Thursday", "Friday"),
                    page.replace("9.13am", "9.13pm"), page.replace("Closed", "Open"),
                    page.replace("status-closed", "status-open"), page.replace("Sports Field", "Other", 1),
                    page.replace(sample["option"], "").replace(sample["park"], "").replace(sample["field"], ""),
                    page.replace(sample["field"], ""), page.replace(sample["option"], ""),
                    page.replace("</select>", '<option value="A|B">B</option></select>'),
                    page.replace("summer", "winter")):
            fetch.return_value = (bad.encode(), "text/html", cli.BOARD)
            assert run()[0] == 6
        for error, expected in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4),
                                (cli.nzfetch.Blocked("HTTP 403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = error
            assert run()[0] == expected


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture labels, dates, park matching and failures")
    code, data = run()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["listed"] == len(data["results"]) + data["meta"]["skipped_count"] > 0
        print("[PASS] live board", data["meta"]["listed"])
