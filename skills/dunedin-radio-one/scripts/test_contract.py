#!/usr/bin/env python3
"""Verify weekly slots and overnight endings offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())["html"]


def invoke(code, response, *args, day="2026-12-24", final=cli.URL):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out, \
            patch.object(cli.nztime, "now", return_value=datetime.fromisoformat(day).replace(tzinfo=cli.nztime.NZ)):
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = response.encode(), "text/html", final
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


prefix, monday = SAMPLE.split("\n", 1)
monday, footer = monday.split("<div id='footer'>")
PAGE = prefix + "".join(monday.replace("Monday", d).replace("monday", d.lower()) for d in cli.DAYS) + "<div id='footer'>"


def check_fixture():
    data = invoke(0, PAGE, "--day", "monday", "--query", "show")
    assert data["meta"]["latest_data"] == "2026-12" and data["meta"]["total"] == 7
    assert data["meta"]["returned"] == 1 and not data["meta"]["other_month"]
    row, = data["results"]
    assert row["start"] == "23:00" and row["end"] == "01:00" and row["ends_next_day"]
    assert row["title"] == "Example & Show" and row["presenter"] is None
    noon = PAGE.replace("11:00pm to 1:00am", "12:00pm to 1:00pm")
    data = invoke(0, noon, "--day", "Sunday", day="2027-01-01")
    assert data["meta"]["other_month"] and "Month differs" in data["meta"]["warning"]
    assert not data["results"][0]["ends_next_day"] and data["results"][0]["start"] == "12:00"
    midnight = invoke(0, PAGE.replace("1:00am", "12:00am"))
    assert midnight["results"][0]["end"] == "00:00"


def check_filters_and_partial():
    shows = PAGE.replace("class='dj'></span>", "class='dj'>Te Ārohi–O’Neil</span>", 1)
    row, = invoke(0, shows, "--day", "rahina", "--presenter", "Arohi-O'Neil", "--query", "show")["results"]
    assert row["day_maori"] == "Rāhina" and row["day"] == "Monday"
    for alias, day in (("Rātū", "Tuesday"), ("Wenerei", "Wednesday"), ("SUN", "Sunday")):
        assert invoke(0, PAGE, "--day", alias)["results"][0]["day"] == day
    invoke(2, shows, "--presenter", " ’ ")
    invoke(2, shows, "--day", "Tuesday", "--presenter", "Arohi")
    for bad in (PAGE.replace("monday/example", "other/example"), PAGE.replace("11:00pm", "xx", 1),
                PAGE.replace("class='time'", "class='old'", 1)):
        data = invoke(0, bad)
        assert len(data["results"]) == 6 and data["meta"]["total"] == 7
        assert data["meta"]["skipped"] == 1 and data["meta"]["skipped_names"] == ["Monday Example & Show"]
        assert "No shows listed" not in data["meta"]["warning"]
        invoke(6, bad, "--day", "Monday")
    missing_title = invoke(0, PAGE.replace("class='title'", "class='other'", 1))
    assert missing_title["meta"]["skipped_names"] == ["Monday example"]
    extra = monday[monday.index("<a class='show'"):monday.index("</a></div>") + 4]
    gap = PAGE.replace("</a></div>", "</a>" + extra.replace("/example", "/next") + "</div>", 1)
    assert "Gap or overlap" in invoke(0, gap)["meta"]["warning"]
    ambiguous = PAGE.replace("href='/programme/monday/example'", """href="/wrong" href='/programme/monday/example'""")
    assert invoke(0, ambiguous)["meta"]["skipped_names"] == ["Monday Example & Show"]
    invoke(6, ambiguous, "--day", "Monday")


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    for args in (["--day", "today"], ["--query", "missing"], ["--query", " "], ["--page", "2"]):
        invoke(2, PAGE, *args)
    for bad in ("", SAMPLE, PAGE[:-4], PAGE.replace("1:00am", "11:00pm"), PAGE.replace("Sunday", "Friday"),
                PAGE.replace("class='time'", "class='old'"),
                PAGE.replace("December", "Invalid"), PAGE.replace("1:00am", "13:45pm")):
        invoke(6, bad)
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] weekdays, month label, overnight and noon slots, malformed and unavailable pages")
    return 0


def check_empty():
    import re
    pattern = "<a class='show'.*?</a>"
    empty = re.sub(pattern, "", PAGE, flags=re.S)
    invoke(6, PAGE + '<link rel="alternate next" href="/2">')
    invoke(6, "<template>" + PAGE + "</template>")
    week = invoke(0, empty)
    assert week["results"] == [] and "No shows listed" in week["meta"]["warning"]
    invoke(6, empty.replace("<div id='footer'>", "Programme unavailable<div id='footer'>"))
    invoke(2, re.sub(pattern, "", PAGE, count=1, flags=re.S), "--day", "Monday")
    invoke(0, PAGE, final=cli.URL + "/")
    invoke(6, PAGE, final=cli.URL + "/other")
    invoke(6, PAGE + '<a rel="next">')
    mixed = invoke(0, re.sub(pattern, "", PAGE, count=1, flags=re.S))
    assert len(mixed["results"]) == 6 and "No shows listed for Monday" in mixed["meta"]["warning"]
    invoke(6, PAGE.replace("class='show'", "class='programme'"))


if __name__ == "__main__":
    check_empty()
    check_filters_and_partial()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    raise SystemExit(main())
