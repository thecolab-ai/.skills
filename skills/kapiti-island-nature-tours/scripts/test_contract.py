#!/usr/bin/env python3
"""Offline island package checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import GUIDED, NIGHT, SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args):
    out = io.StringIO()
    with patch.object(cli, "fetch_text", side_effect=[page]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    for final, code in (("day-trips", 0), ("guided-tours/", 6)):
        reply = SAMPLE.encode(), "text/html", cli.ROOT + final
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()):
            assert cli.main(["day", "--json"]) == code
    paged = SAMPLE.replace("</html>", '<link rel = "nofollow next" href="/more"></html>')
    invoke(paged, 6, "day")
    invoke(SAMPLE, 2, "unknown")
    invoke("", 6, "day")
    invoke(SAMPLE, 0, "day")
    varied = SAMPLE.replace("Kapiti", "Kāpiti").replace("Half-Day", "Half–Day")
    assert len(invoke(varied, 0, "‘DĀY’")["results"]) == 2
    assert len(invoke(NIGHT.replace("night’s", "night's"), 0, "overnight")["results"]) == 3
    invoke(NIGHT.replace("Group bookings", "Group bookings &amp; events $50"), 6, "overnight")
    varied = GUIDED.replace(" —", " –").replace(">—", ">–").replace("Pick-up", "Pick‑up").replace("Drop-off", "Drop–off")
    assert len(invoke(varied, 0, "guided")["results"]) == 2
    for a, b in (("per adult", "per family"), ("Departures are from", ""),
                 ("DOC permit", ""), ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>')):
        invoke(SAMPLE.replace(a, b), 6, "day")
    for invalid in ("13am", "8:75am", "0pm"):
        invoke(SAMPLE.replace("8am", invalid), 6, "day")
    for old, new in (("$99", ""), ("5.5 hours", "0 hours"), ("$169", "$169 or $300")):
        partial = invoke(SAMPLE.replace(old, new), 0, "day")
        assert partial["meta"]["skipped"] == ["Rangatira Experience"]
        assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["partial"]
        assert partial["meta"]["total"] == 2 and partial["meta"]["returned"] == 1
        assert partial["results"][0]["from_per_child"] == "$79"
    invoke(SAMPLE.replace("Need to know", "Under maintenance Need to know"), 6, "day")
    invoke(SAMPLE.replace("Rangatira Experience", "Other"), 6, "day")
    day = SAMPLE.replace("<p>Departures", "<p>Example Loop – Easy Open year-round. Approx 1 hour.</p>"
                         "<p>Other Track - Coast This track is closed from May to July. Approx 30 mins.</p><p>Departures", 1)
    first, second = invoke(day, 0, "day")["results"]
    assert first["walks"][0] == dict(name="Example Loop", duration="Approx 1 hour.", access="Open year-round.")
    assert "May to July" in first["walks"][1]["access"] and second["walks"] == []
    guided = GUIDED.replace("Ferry times", "A 2 hour guided walk. Ferry times").replace(
        "return trip.", "return trip. The ferry ride takes 20 minutes.")
    classic = invoke(guided, 0, "guided")["results"][0]
    assert classic["ferry_duration"] == "20 minutes" and classic["guided_walk_duration"] == "2 hour"
    for stated, expected in (("1.5", "1.5 hour"), ("1–2", None), ("-2", None)):
        changed = guided.replace("2 hour guided", stated + " hour guided")
        assert invoke(changed, 0, "guided")["results"][0]["guided_walk_duration"] == expected
    invoke(SAMPLE.replace("Need to know", "Service unavailable Need to know"), 6, "day")
    assert invoke(GUIDED.replace("Approx", ""), 0, "guided")["meta"]["skipped"] == ["Wellington Return"]
    rooms = NIGHT.replace("<li>Return ferry", "<li>Night walk</li><li>Return ferry").replace(
        "<h1>Cabin</h1>", "<h1>Cabin</h1><ul><li>Shared bathroom</li></ul>").replace("$1,405.00", "TBC")
    night = invoke(rooms, 0, "overnight")
    assert night["meta"]["skipped"] == ["Glamping Tent"] and "Night walk" in night["meta"]["inclusions"]
    assert night["results"][0]["facilities"] == ["Shared bathroom"] and night["results"][1]["minimum"] == "2 people"
    with patch.object(cli, "fetch_text", return_value=rooms), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["overnight"]) == 0
    assert all(v in out.getvalue() for v in ("Night walk", "Shared bathroom", "Skipped 1", "Glamping Tent"))
    invoke(NIGHT.replace("per couple", "per adult"), 6, "overnight")
    refusal = cli.nzfetch.UnexpectedReply("HTTP 405")
    refusal.status = 405
    assert "home" in invoke(refusal, 4, "day")["error"]["message"]
    invoke(cli.nzfetch.Blocked("403"), 4, "day")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "day")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke(limited, 4, "day")["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
