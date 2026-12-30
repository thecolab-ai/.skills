#!/usr/bin/env python3
"""Exercise the job feed offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill
from smoke_test import DAY, SAMPLE, fixture


def invoke(code, args=(), body=SAMPLE):
    data = json.loads(body) if isinstance(body, str) else body
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "fetch_json", side_effect=[data]):
        with patch.object(cli, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime.combine(DAY, datetime.min.time(), cli.NZ)
            assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.FEED and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    assert invoke(0, ["--reference", "ex/123"])["meta"]["total"] == 2
    assert invoke(0, ["--title", "ma’ori", "--location", "Whangārei"])["meta"]["returned"] == 1
    with patch.object(cli, "PAGE_SIZE", 1):
        assert invoke(0)["meta"]["next_page"] == 2
        second = invoke(0, ["--page", "2"])
        assert second["results"][0]["title"] == "Nurse" and not second["meta"]["paging_complete"]
    for args in (["--reference", "EX"], ["--title", "  "], ["--location", "’"], ["--location", "unknown"], ["--page", "0"],
                 ["--page", "2"], ["--title", "maori", "--location", "South"]):
        invoke(2, args)
    for old, new in (('"count":"2"', '"count":"3"'), ("jobtype", "contract")):
        invoke(6, body=SAMPLE.replace(old, new))
    for old, new, position in (("05-Dec", "32-Dec", 1), ("04-Dec-2026", "04-Dec-2099", 2),
                               ("10-Dec", "01-Dec", 2), ("/jobs/", "//foreign/", 1),
                               ("19739&amp;", "12345&amp;", 2), ("<MULTIH08B>", "<UNKNOWN>", 2)):
        partial = invoke(0, body=SAMPLE.replace(old, new))
        info = partial["meta"]
        assert info["partial"] and info["skipped_count"] == 1 and not info["paging_complete"]
        assert info["feed_total"] == 2 and info["total"] == info["returned"] == 1
        assert info["skipped"][0]["position"] == position and info["skipped"][0]["reference"] == "EX/123"
        assert partial["results"][0]["location"] == ("Canterbury" if position == 1 else "Northland")
    data = json.loads(SAMPLE)
    group = data["RASP"]["JOBS"][0]
    group["jobs"].append(group["jobs"][0])
    group["total"][0]["count"] = "3"
    assert invoke(0, body=data)["meta"]["skipped"][0]["position"] == 3
    group["jobs"][2] = None
    partial = invoke(0, body=data)
    assert partial["meta"]["total"] == 2
    output = io.StringIO()
    with patch.object(cli, "run", return_value=partial), redirect_stdout(output):
        assert smoke_test.main() == 0
    assert "[PASS] live Health NZ advertisements 2 skipped 1" in output.getvalue()
    group.update(jobs=[], total=[{"count": "1"}])
    invoke(6, body=data)
    invoke(4, body=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, body=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    invoke(5, body=cli.nzfetch.FetchError("timeout"))


def check_filters():
    sample = SAMPLE.replace("EX/123", "EX-123")
    assert len(invoke(0, ["--reference", "“ex–123”"], sample)["results"]) == 2
    invoke(2, ["--reference", "EX-123–"], sample)
    invoke(2, ["--reference", "–EX-123"], sample)
    distinct = sample.replace("EX-123", "EX 123", 1)
    assert invoke(0, ["--reference", "ex-123"], distinct)["meta"]["total"] == 1
    invoke(2, ["--reference", "’"])
    invoke(2, ["--job-type", "–"])
    assert "filters" in invoke(2, ["--job-type", "casual", "--location", "South"])["error"]["message"]
    data = json.loads(sample)
    job = data["RASP"]["JOBS"][0]["jobs"][1]
    job.update(exp1="33", exp2="<MULTIH07B>", exp3="M&#257;ori health")
    row, = invoke(0, ["--job-type", "full–time"], data)["results"]
    assert row["expertise"] == ["Māori health"] and row["location"] == "Canterbury"
    job["closedate"] = "bad"
    missed = invoke(6, ["--job-type", "full-time"], data)
    assert missed["meta"]["skipped"][0]["title"] == "Nurse"
    out = io.StringIO()
    data["RASP"]["JOBS"][0]["jobs"][0]["exp1"] = "Clinical"
    with patch.object(cli, "fetch_json", return_value=data), redirect_stdout(out), \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime.combine(DAY, datetime.min.time(), cli.NZ)
        assert cli.main([]) == 0
    assert "skipped 1" in out.getvalue() and "EX-123" in out.getvalue()
    assert "Expertise Clinical" in out.getvalue() and "latest verified post" in out.getvalue()


def check_conflicts():
    data = json.loads(SAMPLE)
    group = data["RASP"]["JOBS"][0]
    first, second = group["jobs"]
    second.update(positionTitle="Nurse &lt; 0.6 FTE", exp1="&lt;MULTIH07B&gt;", exp2="&nbsp;", exp3="&#xfffd;")
    group["jobs"].append(dict(first, closedate="01-Jan-2027"))
    group["total"][0]["count"] = "3"
    result = invoke(0, body=data)
    assert [s["position"] for s in result["meta"]["skipped"]] == [1, 3]
    row, = result["results"]
    assert row["location"] == "Canterbury" and row["title"] == "Nurse < 0.6 FTE" and row["expertise"] == []
    assert invoke(6, ["--page", "2"], data)["meta"]["partial"]
    assert invoke(6, ["--location", "Northland"], data)["meta"]["partial"]


def check_empty():
    empty = json.loads(SAMPLE)
    empty["RASP"]["JOBS"][0].update(jobs=[], total=[{"count": "0"}])
    doc = invoke(0, ["--title", "nurse"], empty)
    assert doc["results"] == [] and doc["meta"]["feed_total"] == 0
    assert "No jobs listed" in doc["meta"]["notice"]
    with patch.object(cli, "fetch_json", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0 and "No jobs listed" in out.getvalue()
    invoke(2, ["--page", "2"], empty)
    invoke(6, body=dict(empty, error="Unavailable"))
    empty["RASP"]["JOBS"][0]["next"] = 2
    invoke(6, body=empty)


def check_redirects():
    url = cli.FEED
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', "", url.replace("?", "/?"))):
        assert cli.fetch_json(url, allowed_hosts={cli.HOST}, timeout=15) == {}
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', "", url.split("?")[0])):
        error = cli.run([])["error"]
        assert error["code"] == 6 and "Redirect" in error["message"]


if __name__ == "__main__":
    check_redirects()
    check_empty()
    check_filters()
    check_conflicts()
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
