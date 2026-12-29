#!/usr/bin/env python3
"""Check Thornton sale cards against calendar entries."""
import io
from datetime import datetime, timezone
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
F = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = (F["grid"] + F["venue"] + '<div class="margin-bottom-10"></div><script>events: '
        + json.dumps([F["event"]]) + ',</script></html>')


def invoke(code, response, *args):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.side_effect = lambda url, **kw: (response.encode(), "text/html", url)
        with patch.object(cli, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
            result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    invoke(6, PAGE + '<link rel="nofollow next" href="/part2">')
    blank = PAGE.split("<span")[0] + "<script>events: [],</script></html>"
    empty = invoke(0, blank)
    assert empty["results"] == [] and "No auctions listed" in empty["meta"]["warning"]
    invoke(6, blank.replace("<script>", '<a href="/auctions/detail/bw133322"></a><script>'))
    invoke(6, PAGE.replace(json.dumps([F["event"]]), "[]"))
    invoke(6, blank.replace("<script>", "Unable to load<script>"))
    invoke(6, "<h1>Service unavailable</h1>" + blank)
    invoke(6, blank.replace("<script>", "<a rel='next'></a><script>"))
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (PAGE.encode(), "text/html", cli.BASE)
        assert cli.lookup([])["results"]
        fetch.return_value = (PAGE.encode(), "text/html", cli.URL + "archive")
        assert cli.lookup([])["error"]["code"] == 6
    data = invoke(0, PAGE, "--id", "133322", "--query", "auction")
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == 1
    row, = data["results"]
    assert row["end_nz"] == "2027-01-14T13:00:00+13:00" and not row["listed_end_passed"]
    assert row["start_label"] == "Dec 23 @ 8:00pm NZDT (Start)"
    assert row["venue"] == "Example venue" and row["url"].endswith("/auctions/detail/bw133322")


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    assert invoke(0, PAGE.replace(F["venue"], ""))["results"][0]["venue"] is None
    winter = PAGE.replace("01-14", "06-14").replace("Jan", "Jun").replace("1:00pm NZDT", "1:00pm NZST")
    assert invoke(0, winter)["results"][0]["end_nz"].endswith("+12:00")
    invoke(2, PAGE, "--id", "unknown")
    invoke(2, PAGE, "--id", "133")
    invoke(2, PAGE, "--query", "absent")
    invoke(2, PAGE, "--query", " ")
    invoke(2, PAGE, "--page", "2")
    first, script = PAGE.split("<script>")
    mixed = (first + first.replace("133322", "133323") + "<script>" + script.replace(
        json.dumps([F["event"]]), json.dumps([F["event"], dict(F["event"], id="133323",
                                                                url="/auctions/detail/bw133323")])))
    marker = '<div class="margin-bottom-10">'
    detailed = mixed.replace("Example venue", "Otahuhu - West", 1).replace(
        marker, marker + "<b>VIEWING:</b>Tue 10am<br>COLLECTION: Fri 2pm Questions? More here", 1)
    result = invoke(0, detailed, "--query", "“Ōtāhuhu–West”")
    row, = result["results"]
    assert row["sale_id"] == "133322" and row["viewing"] == "Tue 10am" and row["collection"] == "Fri 2pm"
    assert "may be stale" in result["meta"]["warning"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(detailed.encode(), "", cli.URL)), \
            redirect_stdout(io.StringIO()) as output:
        assert cli.main(["--query", "Otahuhu"]) == 0
    assert "Viewing | Tue 10am" in output.getvalue() and "Collection | Fri 2pm" in output.getvalue()
    other, = invoke(0, detailed, "--id", "133323")["results"]
    assert other["viewing"] is None and other["collection"] is None
    for text, viewing, collection in (
            ("VIEWING:<br>COLLECTION: Friday", None, "Friday"),
            ("COLLECTION: Fri<br>VIEWING: Tue", "Tue", "Fri"),
            ("VIEWING: Tue COLLECTION: PLEASE NOTE unrelated", "Tue", None),
            ("<del>VIEWING: Tuesday</del> COLLECTION: Friday", None, "Friday"),
            ("<!-- VIEWING: Tuesday --> COLLECTION: Friday", None, "Friday")):
        row, = invoke(0, PAGE.replace(marker, marker + text))["results"]
        assert (row["viewing"], row["collection"]) == (viewing, collection), text
    for note, field in (("On‑site viewing is available on weekdays.", "viewing"),
                        ("Collections from Tuesday.", "collection")):
        row, = invoke(0, PAGE.replace(marker, marker + note + " PLEASE NOTE unrelated"))["results"]
        assert row[field] == note
    for broken in (mixed.replace("Add to Calendar", "missing", 1),
                   mixed.replace('"id": "133322"', '"id": null', 1),
                   mixed.replace(marker, "<div>", 1)):
        result = invoke(0, broken)
        assert result["meta"]["skipped_ids"] == ["133322"] and result["meta"]["skipped_count"] == 1
        assert [r["sale_id"] for r in result["results"]] == ["133323"]
        invoke(6, broken, "--id", "133322")
    broken = mixed.replace('<h2><a href="/auctions/detail/bw133322">', "<h2>", 1)
    assert invoke(0, broken)["meta"]["skipped_ids"] == ["card 1 (missing ID)"]
    invoke(6, broken, "--id", "133322")
    for old, new in (("Dec 23", "unavailable"), ("Dec 23", "Dec 44"), ("Dec 23", "Feb 30"),
                     ("8:00pm", "0:00pm"), ("8:00pm", "8:60pm"), ("8:00pm", "13:00pm")):
        broken = mixed.replace(old, new, 1)
        invoke(6, broken, "--query", "absent")
        data = invoke(0, broken, "--id", "133323")
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["skipped_ids"] == ["133322"] and data["meta"]["total"] == 2
        assert invoke(0, broken)["results"][0]["sale_id"] == "133323"
        invoke(6, broken, "--id", "133322")
    assert "stale" in invoke(0, PAGE.replace("2027", "2025"))["meta"]["warning"]
    invoke(0, PAGE.replace("Dec 23", "Feb 29"))
    for bad in ("", PAGE[:-8], PAGE.replace("Jan 14", "Jan 15"),
                PAGE.replace("1:00pm NZDT", "1:00pm NZST"), PAGE.replace("13:00", "12:00"),
                PAGE.replace("01-14T13", "04-04T02"), PAGE.replace("displayTime", "duration"),
                PAGE.replace("133322", "133321", 1), PAGE.replace(F["grid"], ""), PAGE + '<a rel="next">',
                PAGE.replace("fa-location-dot", "other"), PAGE.replace("Fixture", "Other", 1)):
        invoke(6, bad)
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] filters, integrity, date warning and unavailable responses")
    return 0


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    raise SystemExit(main())
