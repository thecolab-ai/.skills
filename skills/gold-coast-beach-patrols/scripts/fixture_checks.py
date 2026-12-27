"""Synthetic fixture checks for restricted council material."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"

# The shape of the council's own page for a beach with no patrols, with the spans its menu leaves open.
UNPATROLLED = """<!DOCTYPE html>
<html lang="en"><head><title>Example</title></head><body>
<div class="sc-captcha-description"><span class="sc-captcha-description-text"><span></div>
<main><div id="beachID" class="example"></div>
<div data-parse="true" data-order="1"><p>Example is popular with surfers.</p></div><hr />
<div data-parse="true" data-order="2">
<h2>Swimming</h2>
<p><strong>Note:</strong> The beaches are not patrolled. Swimming is not recommended.</p>
</div><hr />
<div data-parse="true" data-order="3"><h2>Facilities</h2><p>Toilets</p></div>
</main></body></html>
"""


def run(*args, expected=0):
    out = io.StringIO()
    with redirect_stdout(out):
        rc = cli.main([*args, "--json"])
    payload = json.loads(out.getvalue())
    assert rc == expected and payload["meta"]["retrieved_at"].endswith("Z"), payload
    if expected:
        assert payload["error"]["code"] == rc and payload["results"] == []
    return payload


def check_fixtures():
    index = (FIXTURES / "index.html").read_text()
    page = (FIXTURES / "patrol.html").read_text()
    args = ("patrol", "Example")
    report = {"shareId": "/app/discover/beaches/example",
              "towerStatus": [{"id": "01", "status": "Closed"}, {"id": "2a", "status": "Open"}]}
    with patch.object(cli.nzfetch, "fetch_text") as fetch, patch.object(cli.nzfetch, "fetch_json") as feed:
        fetch.side_effect = [index, index, index, page]
        assert run("beaches")["meta"]["returned"] == 1
        run("patrol", "missing", expected=2)
        feed.return_value = [report]
        data = run(*args)
        assert data["meta"]["complete"] and "Freshness unknown" in data["meta"]["caveat"]
        a, b = data["results"][0]["towers"]
        assert a["reported_status"] == "Closed" and "surveillance" in a["schedule"]
        assert b["tower"] == "2A" and b["reported_status"] == "Open"
        fetch.side_effect = [index, page.replace("two patrol", "three patrol"), index, page]
        mismatch = run(*args)
        assert not mismatch["meta"]["complete"] and "Partial schedule" in mismatch["meta"]["gaps"][0]
        feed.return_value = [dict(report, towerStatus=report["towerStatus"][1:])]
        partial = run(*args)
        assert not partial["meta"]["complete"] and partial["results"][0]["towers"][0]["reported_status"] is None
        fetch.side_effect = [index, UNPATROLLED]
        feed.side_effect = AssertionError("no report expected")
        unpatrolled = run(*args)["results"][0]
        assert not unpatrolled["towers"] and "not patrolled" in unpatrolled["notice"]
        note = "<p><strong>Note:</strong> The beaches are not patrolled. Swimming is not recommended.</p>"
        area = '<div data-parse="true" data-order="2">'
        for old, new in ((note, f"<!-- {note} -->"), (note, f"<template>{note}</template>"), (note, f"<div hidden>{note}</div>"),
                         (note, f"<details><summary>Patrols</summary>{note}</details>"), (note, f"<div hidden/>{note}"),
                         (note, f"<script>x = '{note}'</script>"), (area, area.replace(">", " hidden>")),
                         ("</html>", "<style>[data-order='2'] { display: none }</style></html>"),
                         (note, note + "<p>The search is still loading</p>"), (note, note + "<p>Unable to load patrol data.</p>"),
                         (note, note + '<button data-href="?page=2">Next</button>'), (area, "<div>"), ("</main>", ""),
                         ("</html>", ""),
                         (note, "<p>Example has two patrol locations. The northern end is not patrolled.</p>"),
                         (note, "<p>Example has two patrol locations. The beach is not patrolled in winter.</p>"),
                         (note, "<p>Lifeguards patrol daily 8am to 5pm. Areas outside the flags are not patrolled.</p>"),
                         (note, note.replace("Swimming is not recommended.", "Patrols operate daily.")),
                         (note, note + "<h3>Station 1</h3><p>8am to 5pm</p>")):
            assert old in UNPATROLLED
            fetch.side_effect = [index, UNPATROLLED.replace(old, new)]
            run(*args, expected=6)
        fetch.side_effect = [index, page.replace("<h2>Swimming", "<p>Unable to load more listings</p><h2>Swimming")]
        run(*args, expected=6)
        for link in ("<link href='?page=2' rel=next>", '<a href="?page=2"><span>Next</span></a>'):
            fetch.side_effect = [index.replace("</html>", link + "</html>")]
            run("beaches", expected=6)
        print("[PASS] fixture missing reports, conflicting totals, surveillance and unpatrolled sites")
        for bad in ("", page[:-10], page.replace("Tower 2A", "Tower 1"), page.replace("Swimming", "Towers"),
                    page.replace("<strong>", ""), page.replace("two patrol", "several patrol")):
            fetch.side_effect = [index, bad]
            run(*args, expected=6)
        for bad in ([], [report, report], [dict(report, towerStatus=[{"id": "9", "status": "Open"}])]):
            fetch.side_effect = [index, page]
            feed.side_effect = [bad]
            run(*args, expected=6)
        fetch.side_effect = [index, page]
        feed.side_effect = cli.nzfetch.FetchError("unavailable")
        run(*args, expected=5)
        for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = exc
            failure = run(*args, expected=code)
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "120"
    print("[PASS] fixture changed, partial, missing, blocked and rate-limited data")
