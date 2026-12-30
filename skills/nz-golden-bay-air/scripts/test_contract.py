#!/usr/bin/env python3
"""Offline flight table checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, NOW, ROUTE, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, page=SAMPLE, failure=None, now=NOW, final=cli.URL):
    output = io.StringIO()
    reply = (page.encode(), "text/html", final)
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=failure), \
            patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "ROUTES", {"karamea-takaka": ROUTE}):
        clock.now.return_value = now
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected and "status" not in data, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if expected:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    check_fixture()
    data = invoke("karamea-takaka")
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == 1
    assert data["results"][0]["season_to"] == "2024-04-30"
    assert "Min 3 fares" in data["results"][0]["notes"]
    for route in ("“Kāramea–Tākaka”", "Tākaka to Karamea", "Tākaka→Karamea"):
        assert invoke(route)["results"] == data["results"]
    assert cli.route_key("Karamea to Nelson") == "karamea-nelson"
    for route in ("Nelson→Karamea", "Karamea⇄Nelson"):
        try:
            cli.route_key(route)
        except cli.argparse.ArgumentTypeError:
            continue
        raise AssertionError(route)
    labels = ('<label for="Adults">Adult 12+</label><label for="Children">Child 2-11</label>'
              '<label for="Infants">Infant &lt;2</label>')
    assert invoke(page=labels + SAMPLE)["meta"]["passenger_labels"] == ["Adult 12+", "Child 2-11", "Infant <2"]
    invoke(expected=6, final="https://goldenbayair.co.nz/")
    for old, new in (("9:30am", "8:00am"), ("Th Fri", "Unknown"), ("9:30am", "")):
        partial = invoke(page=SAMPLE.replace(old, new, 1))
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1
        assert meta["skipped"][0]["direction"] == "Karamea→Takaka" and meta["skipped"][0]["depart"] == "9:00am"
        rows = partial["results"][0]["schedules"][0]["rows"]
        assert len(rows) == 4 and rows[0]["period"] == "1 May-31 May" and rows[0]["depart"] == "2:00pm"
    partial = invoke(page=SAMPLE.replace("$111pp", ""))
    assert partial["meta"]["skipped"][0]["direction"] == "Takaka→Karamea"
    assert partial["results"][0]["fare_table"] == data["results"][0]["fare_table"][:2]
    conflict = invoke(page=SAMPLE.replace("2:00pm", "9:00am", 1))
    assert conflict["meta"]["skipped_count"] == 2
    assert len(conflict["results"][0]["schedules"][0]["rows"]) == 3
    for departure in ("09:00am", "9:00AM"):
        clash = invoke(page=SAMPLE.replace("2:00pm", departure, 1))
        assert clash["meta"]["skipped_count"] == 2
    clash = SAMPLE.replace("2:00pm", "9:00am", 1).replace("2:30pm", "invalid", 1)
    assert invoke(page=clash)["meta"]["skipped_count"] == 2
    for period in ("31 Feb-31 May", "1 May-31 Xyz"):
        invalid = invoke(page=SAMPLE.replace("1 May-31 May", period, 1))
        assert invalid["meta"]["skipped_count"] == 2
        assert invalid["results"][0]["schedules"][0]["rows"][0]["days"] == "Contact us"
    partial = invoke(page=labels + SAMPLE.replace("$111pp", ""))
    with patch.object(cli, "lookup", return_value=partial), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped rows 1" in out.getvalue() and "Adult 12+" in out.getvalue()
    foot = '<tr><td>*1 Jan only</td><td>&nbsp;</td><td>&nbsp;</td></tr>'
    special = SAMPLE.replace("Th Fri", "Th Fri*", 1).replace('<tr><td colspan', foot + '<tr><td colspan')
    assert invoke(page=special)["results"][0]["schedules"][0]["footnotes"] == ["*1 Jan only"]
    # A two-row span cannot reach past a footnote to the third row.
    interrupted = SAMPLE.replace("Th Fri", "Th Fri*", 1).replace("<tr><td>2:00pm", foot + "<tr><td>2:00pm")
    invoke(expected=6, page=interrupted)
    invoke("unknown", expected=2)
    assert "Outside published season" in invoke(now=datetime(2024, 5, 1))["meta"]["warning"]
    for page in ("", SAMPLE[:-15], SAMPLE.replace("Arrive", "Other"),
                 SAMPLE.replace("Fri", "Fri*"), SAMPLE.replace('rowspan="2"', ""),
                 SAMPLE.replace("Min 3 fares", "Other"), SAMPLE.replace("Takaka Flight Karamea", "Unknown"),
                 SAMPLE.replace("1 May 2023", "31 Feb 2023"), SAMPLE.replace("May/Oct", "Nov/Apr"),
                 SAMPLE.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(expected=6, page=page)
    invoke(expected=4, failure=cli.nzfetch.Blocked("403"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("timeout"))
    data = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert data["error"]["retry_after"] == "60"


if __name__ == "__main__":
    import cli
    import nztime
    assert cli.NZ is nztime.NZ

    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("season, shared periods, footnotes, fares, invalid times and network failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
