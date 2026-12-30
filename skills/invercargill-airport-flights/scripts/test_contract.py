#!/usr/bin/env python3
"""Offline flight board, filter and failure checks."""
import json
from pathlib import Path
import re
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def query(*args, page=SAMPLE, code=0, final=cli.URL):
    reply = (page.encode(), "text/html", final) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def check():
    check_fixture()
    board = query(page='<meta property="article:modified_time" content="2025-11-26">' + SAMPLE)
    meta = board["meta"]
    assert meta["flight_date"] is None and "latest_data" not in meta and "unknown" in meta["note"]
    assert meta["total"] == 2 and meta["counts"] == {"arrivals": 1, "departures": 1}
    out, incoming = board["results"]
    assert query("--flight", "nz699")["results"] == [incoming]
    for code in ("SQ4514", "qf 8616", "NZ5704"):
        assert query("--direction", "departures", "--flight", code)["results"] == [out]
    for args in (("--direction", "east"), ("--flight", "699"), ("--flight", "NZ9999"),
                 ("--flight", "QF8616", "--direction", "arrivals"), ("--page", "2")):
        query(*args, code=2)
    blank = SAMPLE.replace(">2<", "><").replace("As Scheduled", "")
    result = query(page=blank)["results"][1]
    assert result["gate"] is None and result["status_text"] is None
    empty = re.sub("<tr><td>.*?</tr>", "", SAMPLE, count=1)
    partial = query(page=empty)
    assert partial["results"] == [incoming] and partial["meta"]["unknown_directions"] == ["departures"]
    assert query("--direction", "arrivals", page=empty)["results"] == [incoming]
    assert query("--flight", "nz699", page=empty)["results"] == [incoming]
    query("--flight", "NZ9999", page=empty, code=6)
    query("--direction", "arrivals", "--flight", "NZ9999", page=empty, code=2)
    query("--direction", "departures", page=empty, code=6)
    done = finished_row()
    query(page=re.sub("<tr><td>.*?</tr>", done.replace("5", "4"), SAMPLE), code=6)
    for count in (1, 2):
        data = query(page=re.sub("<tr><td>.*?</tr>", done, SAMPLE, count=count))
        assert len(data["results"]) == 2 - count and "No more flights" in data["meta"]["note"]
    for page in (SAMPLE.replace("08:35", "25:90"), SAMPLE.replace("SQ 4514", "oops"),
                 SAMPLE.replace("<td><div>2</div></td>", "")):
        data = query(page=page)
        assert len(data["results"]) == 1 and "Skipped 1" in data["meta"]["note"]
    for page in ("", SAMPLE[:-15], SAMPLE.replace("Gate", "Stand"),
                 SAMPLE.replace("Arriving From", "Departing To"), SAMPLE + '<a rel="next">Next</a>',
                 empty.replace("<tbody>", "<tbody>Unavailable"), SAMPLE.replace("<tr>", "<row>")):
        query(page=page, code=6)
    query(page=cli.nzfetch.FetchError("timeout"), code=5)
    query(page=cli.nzfetch.Blocked("403"), code=4)
    limited = query(page=cli.nzfetch.RateLimited("429", retry_after="90"), code=4)
    assert limited["error"]["retry_after"] == "90"


def finished_row():
    message = (Path(__file__).parents[1] / "tests/fixtures/no-more-flights.txt").read_text().strip()
    return f'<tr><td colspan="5">{message}</td></tr>'


def check_answers():
    import io
    from contextlib import redirect_stdout
    page = SAMPLE.replace("08:35", '<span class="time-strike">08:35</span>'
                          '<span class="time-delay">08:52</span>').replace("As Scheduled", "Delayed", 1)
    row, = query("--flight", "“qf–8616”", "--airport", "Chrīstchurch", page=page)["results"]
    assert (row["time_display"], row["time_struck"], row["time_revised"]) == ("08:35 08:52", "08:35", "08:52")
    assert row["status_text"] == "Delayed"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)), \
            redirect_stdout(io.StringIO()) as output:
        assert cli.main(["--airport", "Christchurch"]) == 0
    assert "08:52 (08:35 crossed out)" in output.getvalue() and "Auckland" not in output.getvalue().splitlines()[-1]
    assert query("--airport", "Auckland")["results"][0]["time_revised"] is None
    query("--airport", " ’ ", code=2)
    query("--airport", "Auckland", "--direction", "departures", code=2)
    query("--airport", "Auck", code=2)
    for bad in (page.replace("08:52", "25:15"), page.replace("time-delay", "other"),
                SAMPLE.replace("08:35", "08:35 09:00"), SAMPLE.replace("08:35</span>", "08:35"),
                SAMPLE.replace("Christchurch", "Chri�stchurch")):
        partial = query(page=bad)
        assert [r["flight"] for r in partial["results"]] == ["NZ 0699"]
        assert "Skipped 1" in partial["meta"]["note"] and "NZ 5704" in partial["meta"]["note"]
        query("--airport", "Christchurch", page=bad, code=6)
    query(page="<h1>Service unavailable</h1>" + re.sub("<tr><td>.*?</tr>", finished_row(), SAMPLE), code=6)
    query(page="<p>Flight board unavailable</p>" + SAMPLE, code=6)
    assert query(page=SAMPLE.replace("As Scheduled", "Unavailable", 1))["results"][0]["status_text"] == "Unavailable"


def check_empty_results():
    import io
    from contextlib import redirect_stdout
    query(page=re.sub("<tr><td>.*?</tr>", "", SAMPLE), code=6)
    page = re.sub("<tr><td>.*?</tr>", finished_row(), SAMPLE)
    assert not query("--direction", "arrivals", page=page)["meta"]["unknown_directions"]
    query(page="<!--" + page + "-->", code=6)
    query(page=page, final=cli.URL.rstrip("/"))
    query(page=page, final=cli.URL + "?page=2", code=6)
    query(page=page, final="https://invercargillairport.co.nz/", code=6)
    for flags in (["--json"], []):
        reply = page.encode(), "text/html", cli.URL
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
            assert cli.main([*flags]) == 0
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No flights listed" in out.getvalue()
    query("--flight", "NZ9999", page=SAMPLE.replace("08:35", "25:90"), code=6)


def check_board_variants():
    attributed = SAMPLE.replace("<tbody>", '<tbody class="rows">')
    assert query(page=attributed)["results"] == query()["results"]
    other = SAMPLE.replace("Stewart Island Flights", "Stewart Island Flights temporarily unavailable")
    assert query(page=other)["results"] == query()["results"]
    query(page=SAMPLE.replace("</body>", "<p>Flight board unavailable</p></body>"), code=6)
    labelled = SAMPLE.replace("08:35", "08:35 NZDT")
    row, = query("--flight", "NZ5704", page=labelled)["results"]
    assert row["time_display"] == "08:35 NZDT" and row["time_revised"] is None
    revised = SAMPLE.replace("08:35", '<span class="time-strike old">08:35</span>'
                             '<span class="new time-delay">08:52</span>')
    assert query("--flight", "NZ5704", page=revised)["results"][0]["time_revised"] == "08:52"
    query(page=SAMPLE.replace("</html>", '<link rel = "next" href="/page/2/"></html>'), code=6)


if __name__ == "__main__":
    check_board_variants()
    check_answers()
    check_empty_results()
    check()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
