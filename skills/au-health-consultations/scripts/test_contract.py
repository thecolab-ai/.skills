#!/usr/bin/env python3
"""Offline consultation feed and CLI checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=timezone.utc)


HEALTH_TITLE = "<title>Find activities - 1 result - Australian Government Department of Health, Disability and Ageing - Citizen Space</title>"
TGA_TITLE = "<title>Find activities - 2 results - Therapeutic Goods Administration - Citizen Space</title>"


def finder(title, count):
    return (title + '<option value="open" selected="selected">Open</option>'
            + f'<p class="cs-results-count">{count}</p>'
            + '<ul id="consultations"><li\n data-consultation-state="open"></li></ul></html>')


HEALTH = finder(HEALTH_TITLE, "1 result")
TGA = finder(TGA_TITLE, "2 results")


def invoke(code, *args, pages=(HEALTH, TGA), feeds=None):
    out = io.StringIO()
    if feeds is None:
        feeds = list(json.loads(smoke_test.SAMPLE.read_text(encoding="utf-8")).values())
    with patch.object(cli, "datetime", Clock), redirect_stdout(out), patch.object(cli.time, "sleep"), \
            patch.object(cli, "fetch_text", side_effect=pages), \
            patch.object(cli, "fetch_json", side_effect=feeds):
        assert cli.main(["find", *args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_feeds():
    smoke_test.check_fixture()
    data = invoke(0, "REVIEW", "--by", "2027-01-15")
    assert data["meta"]["total"] == 3 and data["meta"]["returned"] == 2
    assert {r["hub"] for r in data["results"]} == {"health", "tga"}
    assert invoke(0, "--by", "2027-01-14")["results"] == []
    assert "unknown" in invoke(0, "unlisted")["meta"]["note"]
    for args in (["--hub", "other"], ["--by", "2026-02-29"], [" "], ["--page", "2"]):
        invoke(2, *args)
    sample = smoke_test.SAMPLE.read_text(encoding="utf-8")
    a, b = json.loads(sample).values()
    for bad in (HEALTH_TITLE, HEALTH.replace('value="open"', 'value="closed"'),
                HEALTH.replace('>1 result<', '>2 results<'), HEALTH.replace("</html>", "Under maintenance</html>"),
                HEALTH.replace("consultations", "other")):
        invoke(6, "unlisted", pages=[bad, TGA])
    invoke(2, "--include-overview")
    described = [dict(b[0], department="Example office",
                      overview='<p>Hawke&#8217;s <b>Bay</b> review</p>'),
                 dict(b[1], overview='<a href="/hawkes-bay">Something else</a><!-- Hawkes Bay -->')]
    options = dict(pages=[TGA], feeds=[described])
    assert not invoke(0, "Hawkes Bay", "--hub", "tga", **options)["results"]
    row, = invoke(0, "Hāwke’s–Bay", "--include-overview", "--hub", "tga", **options)["results"]
    assert row["department"] == "Example office" and row["matched_in"] == "overview" and "overview" not in row
    assert cli.overview_text("<p>&amp;copy;<script>ignore</script></p>") == "&copy;"
    invoke(6, "unlisted", "--include-overview", "--hub", "tga", pages=[TGA],
           feeds=[[dict(b[0], overview="Start<style>unfinished"), described[1]]])
    formatted = dict(b[0], overview='<p title="A > private phrase">Mā<strong>ori</strong></p><p>review</p>')
    for phrase, expected in (("Māori review", 1), ("private phrase", 0)):
        matches = invoke(0, phrase, "--include-overview", "--hub", "tga",
                         pages=[TGA], feeds=[[formatted, described[1]]])
        assert len(matches["results"]) == expected
    with patch.object(cli, "datetime", Clock), patch.object(cli.time, "sleep"), \
            patch.object(cli, "fetch_text", return_value=TGA), patch.object(cli, "fetch_json", return_value=described), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["find", "Hawkes Bay", "--include-overview", "--hub", "tga"]) == 0
    assert "Example office" in out.getvalue() and "Matched in overview" in out.getvalue()
    row, = invoke(0, "review", "--include-overview", "--hub", "tga", **options)["results"]
    assert row["matched_in"] == "title"
    invoke(6, "unlisted", "--include-overview", "--hub", "tga", pages=[TGA], feeds=[[described[0], b[1]]])
    empty_overview = [described[0], dict(b[1], overview="<p></p>")]
    unverifiable = invoke(6, "unlisted", "--include-overview", "--hub", "tga", pages=[TGA], feeds=[empty_overview])
    assert unverifiable["meta"]["skipped_count"] == 1
    isolated = invoke(0, feeds=[[{}], b])
    assert isolated["meta"]["skipped_count"] == 1 and len(isolated["results"]) == 2
    # A rejected entry cannot reserve a good entry's link.
    damaged = dict(b[0], title="Malformed", enddate="?")
    partial = invoke(0, feeds=[a, [damaged, b[0]]])
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
    assert "Malformed" in partial["meta"]["skipped"][0] and len(partial["results"]) == 2
    private = invoke(0, feeds=[a, [dict(b[0], title="Withhold", visibility="private"), b[1]]])
    assert "Withhold" not in json.dumps(private)
    conflict = json.dumps(b).replace('"status": "open"', '"status": "closed", "status": "open"', 1)
    with patch.object(cli, "fetch_text", return_value=conflict):
        recovered = cli.fetch_json("https://" + cli.HUBS["tga"] + cli.API)
    result = invoke(0, feeds=[a, recovered])
    assert "Duplicate JSON field" in result["meta"]["note"] and len(result["results"]) == 2
    assert invoke(0, "--hub", "tga", pages=[TGA], feeds=[b])["meta"]["total"] == 2
    invoke(6, feeds=[a, []])
    invoke(6, feeds=[a, b[:1]])
    for bad in (b[0], {}, dict(b[1], enddate="2026/12/01"), dict(b[1], status="closed")):
        result = invoke(0, feeds=[a, [b[0], bad]])
        assert len(result["results"]) == 2 and "Skipped 1: tga activity 2" in result["meta"]["note"]
    invoke(6, pages=[HEALTH, HEALTH])
    zero = HEALTH_TITLE.replace("1 result", "0 results")
    invoke(6, pages=[zero])
    fixtures = smoke_test.SAMPLE.parent
    pages = [(fixtures / f"{hub}-empty.html").read_text() for hub in cli.HUBS]
    none = json.loads((fixtures / "empty.json").read_text())
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, patch.object(cli.time, "sleep"):
        root = "https://" + cli.HUBS["health"]
        finder = (pages[0].encode(), "text/html", root + cli.FINDER)
        args = ["find", "--hub", "health"]
        fetch.side_effect = [(finder[0], finder[1], root + "/consultation_finder/")]
        assert cli.run(args)["error"]["code"] == 6
        for query, code in (("fields=extended", 6), ("st=closed&fields=extended", 6), ("fields=extended&st=open", 0)):
            target = root + cli.API.split("?")[0] + "?" + query
            fetch.side_effect = [finder, (b"[]", "application/json", target)]
            assert cli.run(args).get("error", {}).get("code", 0) == code
        # A duplicate key must not turn a closed activity into an open one.
        conflict = json.dumps(a).replace('"status": "open"', '"status": "closed", "status": "open"')
        assert conflict != json.dumps(a)
        fetch.side_effect = [(HEALTH.encode(), "text/html", root + cli.FINDER),
                             (conflict.encode(), "application/json", root + cli.API)]
        assert cli.run(args)["error"]["code"] == 6
    empty = invoke(0, pages=pages, feeds=[none, none])
    numeric = zero + "</html>"
    assert invoke(0, "--hub", "health", pages=[numeric], feeds=[none])["meta"]["total"] == 0
    invoke(6, "--hub", "health", pages=[numeric], feeds=[a])
    for bad in (numeric.replace("</html>", '<option selected="selected">Closed</option></html>'),
                numeric.replace("</html>", '<ul id="consultations"><li>Activity</li></ul></html>'),
                numeric.replace("</html>", "<ul id='consultations'><li>Activity</li></ul></html>"),
                numeric + "Maintenance", numeric.replace("</html>", "/consult_view</html>"),
                pages[0].replace("</html>", ""), pages[0].replace("Open</option>", "Closed</option>"),
                pages[0].replace("</ul>", "Maintenance</ul>"), pages[0].replace("<p>No results found</p>", ""),
                pages[0].replace("</html>", '<a rel="next"></a></html>')):
        invoke(6, "--hub", "health", pages=[bad], feeds=[none])
    for flags in (["--json"], []):
        args = ["find"] + flags
        with patch.object(cli.time, "sleep"), patch.object(cli, "fetch_text", side_effect=pages), \
            patch.object(cli, "fetch_json", side_effect=[[], []]), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No activities listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    mixed = invoke(0, pages=[pages[0], TGA], feeds=[[], b])
    assert len(mixed["results"]) == 2 and "listed for health" in mixed["meta"]["note"]
    invoke(6, "unlisted", feeds=[a, [b[0], {}]])
    assert empty["results"] == [] and "No activities listed" in empty["meta"]["note"]
    invoke(6, pages=pages, feeds=[a, b])
    stale = invoke(0, feeds=list(json.loads(sample.replace("2027", "2025")).values()))
    assert stale["meta"]["skipped_count"] == 2 and stale["results"][0]["end_date"] == "2100-01-01"
    invoke(6, feeds=list(json.loads(sample.replace("2027", "2025").replace("2100", "2025")).values()))
    for old, new in (("public", "private"), ("open", "closed"),
                     ("startdate", "date"), (".tga.", ".else.")):
        assert old in sample
        invoke(6, feeds=list(json.loads(sample.replace(old, new)).values()))
    invoke(4, pages=[cli.nzfetch.Blocked("403")])
    invoke(5, feeds=[a, cli.nzfetch.FetchError("unavailable")])
    invoke(6, feeds=[a, cli.nzfetch.UnexpectedReply("invalid JSON")])
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(4, feeds=[a, limited])["error"]["retry_after"] == "45"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_feeds()
        report["checks"].append("agency totals, missing data, visibility, activity dates and outages")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
