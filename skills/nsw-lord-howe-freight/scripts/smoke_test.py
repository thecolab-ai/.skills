#!/usr/bin/env python3
"""Offline source fixtures and one bounded live request."""
from contextlib import redirect_stdout
from datetime import timedelta
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data



def check_fixture():
    stamp = cli.datetime.now(cli.timezone.utc).isoformat()
    today = cli.date.today()

    def wrap(body, url):
        return (f'<html><meta property="og:url" content="{url}" />'
                f'<meta property="article:modified_time" content="{stamp}" />{body}</html>')

    def day(delta):
        return (today + timedelta(days=delta)).strftime("%a: %d - %m - %Y").upper()

    def row(voyage, n):
        return (FIXTURES / "voyage.html").read_text().format(
            voyage=voyage, start=day(n), arrival=day(n+1), back=day(n+3))

    def page(first, last):
        return wrap('<h4>The schedule may be subject to change</h4><table><thead><tr>'
                    '<th>Voyage</th><th>ETD Port Macquarie</th><th>ETA Lord Howe Island</th>'
                    '<th>Return from Lord Howe Island</th></thead><tbody><tr></tr>' +
                    first + '</tr>' + last + '</tbody></table>', cli.URL)

    past = row("B1", -10)
    future = row("B2", 10)
    full = page(past, future)
    with patch.object(cli, "read_page", return_value=full):
        code, data = invoke("sailings")
        assert not code and [r["etd_date_passed"] for r in data["results"]] == [True, False]
        code, data = invoke("sailings", "--voyage", "b2")
        assert not code and data["results"][0]["return_from_lord_howe"] == (today + timedelta(days=13)).isoformat()
        assert invoke("sailings", "--voyage", "unknown")[0] == 2
        assert invoke("cutoffs", "--voyage", "b2")[0] == 2
    assert cli.day("TUES: 01- 01 - 2030").isoformat() == "2030-01-01"
    for old in (page(past, row("B2", -5)), full.replace(stamp, "2001-01-01T10:00:00+00:00")):
        with patch.object(cli, "read_page", return_value=old):
            code, data = invoke("sailings")
            assert code == 0 and ("have passed" in data["meta"]["warning"] or "366 days" in data["meta"]["warning"])
    wrong = "SUN" if not day(10).startswith("SUN") else "MON"
    for partial in (full.replace(day(10), wrong + day(10)[3:]), full.replace(day(11), day(7))):
        with patch.object(cli, "read_page", return_value=partial):
            assert invoke("sailings")[1]["meta"]["skipped"] == ["B2"]
            assert invoke("sailings", "--voyage", "B2")[0] == 6
    for bad in ("", full[:-9], full.replace("B2", "B4"),
                full.replace("ETD", "ETA", 1),
                full.replace("</html>", '<a rel="next">Next</a></html>')):
        with patch.object(cli, "read_page", return_value=bad):
            assert invoke("sailings")[0] == 6
    delivery = wrap('<p>Cooler/Freezer/Hazardous waste by 10am</p><p>Contact Hours 6am</p>'
                    '<p>Delivery Hours 6am</p><p>On Ship Departure weeks</p>'
                    '<p><strong>Cut off for Cargo</strong><br>General Cargo Cut off: 2pm<br>'
                    'Freezer Cargo: 8am only</p><p>Unrelated directions</p>'
                    '<p>Delivery of goods should occur on Monday or Tuesday of the week of departure '
                    'between 9am and 1pm. To arrange delivery outside of this time please call the office.</p>',
                    cli.DELIVERY)
    with patch.object(cli, "read_page", return_value=delivery):
        code, data = invoke("cutoffs")
        assert not code and data["meta"]["source_url"] == cli.DELIVERY
        assert "10am" in data["results"][0]["storage_note"] and "8am" in data["results"][0]["cargo_cutoffs"]
        assert "9am and 1pm" in data["results"][0]["goods_delivery_note"]
        assert "outside of this time" in data["results"][0]["goods_delivery_note"]
        assert "delivery" in data["meta"]["warning"]
    with patch.object(cli, "read_page", return_value=delivery.replace("To arrange delivery", "Other")):
        assert invoke("cutoffs")[0] == 6
    with patch.object(cli, "read_page", return_value=delivery.replace("Freezer Cargo:", "")):
        assert invoke("cutoffs")[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli, "read_page", side_effect=exc):
            code, data = invoke("sailings")
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: source rows, filters and failures")
    code, data = invoke("sailings")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["listed"] == len(data["results"]) > 0
    print(f"[PASS] live: {len(data['results'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
