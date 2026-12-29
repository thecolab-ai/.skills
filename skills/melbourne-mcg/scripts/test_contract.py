#!/usr/bin/env python3
"""Check the MCG event list and detail contract offline."""
import json
import io
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import cli
from smoke_test import SAMPLE, PAGE, DAY, check_fixture
from contract_test import audit_skill

EVENT = ["--event", "boxing-day-test-day-1-australia-v-new-zealand"]
DETAIL = SAMPLE["detail"]


def invoke(*args, expected=0, page=PAGE, detail=DETAIL, failure=None, today=DAY):
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = cli.datetime(today.year, today.month, today.day)
        with patch.object(cli, "read_page", side_effect=failure or [page, detail]):
            result = cli.lookup(list(args))
    assert result.get("error", {}).get("code", 0) == expected, result
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    assert bool(result["results"]) == (expected == 0)
    return result


def check_undated_listing():
    tour = (Path(__file__).parents[1] / "tests/fixtures/undated.html").read_text()
    for target, code in ((cli.URL + "/", 0), (cli.ROOT, 6)):
        with (patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", target)),
              patch.object(cli, "datetime", wraps=cli.datetime) as clock):
            clock.now.return_value = cli.datetime(DAY.year, DAY.month, DAY.day)
            result = cli.lookup([])
        assert result.get("error", {}).get("code", 0) == code
    invoke(page=tour, expected=6)
    invoke(page=tour + PAGE.replace("card-event", "other"), expected=6)


def check_event_search():
    tag = '<div class="card-tags"><div class="badge">Test Match</div></div>'
    page = PAGE.replace('<div class="card-title">', tag + '<div class="card-title">', 1)
    for query in ("Test Mātch", "Day–1", "Boxing Day Test"):
        row, = invoke("--title", query, page=page)["results"]
        assert row["category"] == "Test Match" and row["slug"] == EVENT[1]
    round13 = PAGE.replace("bbl16-", "afl-round-13-")
    invoke("--title", "AFL round 1", page=round13, expected=2)
    assert invoke("--title", "AFL round 13", page=round13)["results"][0]["date"] == "2027-01-01"
    first = SAMPLE["cards"][0]
    tagged = first.replace('<div class="card-title">', tag + '<div class="card-title">')
    for cards in (tagged + first, first + tagged):
        data = invoke(page=cards + SAMPLE["cards"][1] + "</html>")
        assert data["meta"]["total"] == 2 and data["results"][0]["category"] == "Test Match"
    conflict = tagged + tagged.replace("Test Match", "BBL") + SAMPLE["cards"][1] + "</html>"
    assert invoke(page=conflict)["meta"]["skipped_count"] == 2


def check_gate_intro():
    intro = '<div class="richtext-table-intro">Gate opening times will be shared here once available.</div>'
    detail = DETAIL.replace('<div class="table-simple">', intro + '<div class="table-simple">')
    row, = invoke(*EVENT, detail=detail)["results"]
    assert row["gate_notes"] == ["Gate opening times will be shared here once available."]


def check_partial():
    for old in ("Saturday", "10:30am", "eventName", "card-title", "data-card-event"):
        page = PAGE.replace(old, "missing", 1)
        data = invoke(page=page)
        assert [r["date"] for r in data["results"]] == ["2027-01-01"]
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1
        assert meta["skipped"][0]["position"] == 1 and "Australia" in meta["skipped"][0]["title"]
        invoke("--title", "New Zealand", page=page, expected=6)
    first = SAMPLE["cards"][0]
    conflict = first.replace("10:30", "11:30") + PAGE
    data = invoke(page=conflict)
    assert data["meta"]["skipped_count"] == 2 and data["meta"]["total"] == 1
    notes = '<div class="richtext-table-content rich-text-spacing"><p>Other gates closed.</p></div>'
    detail = DETAIL.replace("</section>", notes + "</section>").replace('class="item-title"', 'class="other"', 1)
    data = invoke(*EVENT, detail=detail)
    row, = data["results"]
    assert row["gate_notes"] == ["Other gates closed."] and len(row["gates"]) == 2
    assert row["gates"][0]["timing"] == "9:00–11:00am"
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
    skipped, = data["meta"]["skipped"]
    assert skipped["kind"] == "gate" and "Public" in skipped["title"]
    with (patch.object(cli, "datetime", wraps=cli.datetime) as clock,
          patch.object(cli, "read_page", side_effect=[PAGE, detail]), redirect_stdout(io.StringIO()) as out):
        clock.now.return_value = cli.datetime(DAY.year, DAY.month, DAY.day)
        assert cli.main(EVENT) == 0
    assert "Skipped 1" in out.getvalue() and "Other gates closed." in out.getvalue()


if __name__ == "__main__":
    check_gate_intro()
    check_event_search()
    check_partial()
    check_undated_listing()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    check_fixture()
    meta = invoke("--title", "zealand", page=SAMPLE["cards"][0] + PAGE)["meta"]
    assert meta["returned"] == 1 and meta["dated_cards"] == 3 and meta["total"] == 2
    assert invoke("--date", "2027-01-01")["results"][0]["start_local"] == "16:00"
    assert len(invoke(*EVENT)["results"][0]["gates"]) == 3
    assert invoke(*EVENT, detail=DETAIL.replace('id="gates"', 'id="tickets"'))["results"][0]["gates"] is None
    shield = ["--event", "sheffield-shield-day-3---victoria-v-tas"]
    card = SAMPLE["shield_card"] + "</html>"
    detail = SAMPLE["shield_detail"].replace("</html>", '<section id="tickets"></section></html>')
    assert invoke(*shield, page=card, detail=detail)["results"][0]["gates"][0]["timing"] == "2:00pm"
    invoke(*shield, page=card, detail=detail.replace('id="gate-opening-times"', 'id="missing"'), expected=6)
    invoke(*shield, page=card, detail=detail.replace('class="item-title"', 'class="missing"'), expected=6)
    invoke(*EVENT, today=DAY.replace(day=27), expected=2)
    invoke("--title", "unknown", expected=2)
    invoke("--date", "2027-02-29", expected=2)
    invoke("--event", "bad", expected=2)
    invoke(today=DAY.replace(year=2027), expected=6)
    for old in ("card-info-text", "</html>", "data-card-event"):
        invoke(page=PAGE.replace(old, "missing"), expected=6)
    for old in ("Saturday", "10:30am"):
        invoke(page=SAMPLE["cards"][0].replace(old, "missing") + "</html>", expected=6)
    for old in ("10:30AM", "canonical", "item-title", 'id="gates"'):
        assert old in DETAIL
        invoke(*EVENT, detail=DETAIL.replace(old, "missing"), expected=6)
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    rate = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="25"))
    assert rate["error"]["retry_after"] == "25"
    print(json.dumps(report))
