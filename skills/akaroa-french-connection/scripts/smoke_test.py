#!/usr/bin/env python3
"""Check both stop lists and the change notice."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/tour.html").read_text(encoding="utf-8")
HOME = """<html><h2>Premium Scenic Service $80 Adult Return</h2>
<h3 class="text-center">Departs Christchurch <strong>9.00am</strong> - Arrives Akaroa <strong>11.00am</strong></h3>
<h3 class="text-center">Departs Akaroa <strong>4.00pm</strong> - Arrives Christchurch <strong>5.45pm</strong></h3>
<p class="text-center"><strong>TRAVELLER INFORMATION UPDATE:&nbsp;</strong><br>As of the 22nd of June 2026
the collection point is the Old Post Office.</p></html>"""


def invoke(key="to-akaroa", *args):
    output = io.StringIO()
    with redirect_stdout(output):
        code = cli.main([key, *args, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def replies(tour, home):
    return [(tour.encode(), "text/html", cli.URL),
            home if isinstance(home, Exception) else (home.encode(), "text/html", cli.HOME)]


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies(SAMPLE, HOME) * 2) as fetch:
        assert invoke("unknown")[0] == 2 and not fetch.called
        code, data = invoke()
        meta = data["meta"]
        assert not code and meta["total"] == 10 and meta["paging_complete"]
        assert meta["notice_date"] == "2026-06-22" and "booking" in meta["conditions"]
        assert "9.00am" in meta["headline"] and data["results"][0]["time"] == "8.50am"
        assert data["results"][-1]["stop"] == "Old Post Office (80 Rue Lavaud - Akaroa)"
        code, data = invoke("to-christchurch")
        assert not code and data["results"][0]["time"] == "4.00pm" and data["meta"]["adult_return"] == "$80"
        for bad in (SAMPLE + '<link rel = next href="?page=2">', "", SAMPLE[:-15], SAMPLE * 2, SAMPLE + '<a rel="next">',
                    SAMPLE.replace("booking", ""), SAMPLE.replace("daily", ""),
                    SAMPLE.replace("Old Post Office", "New stop", 1), SAMPLE.replace("faq__answer", "missing", 1)):
            fetch.side_effect = replies(bad, HOME)
            assert invoke()[0] == 6
        for bad in (HOME + '<link rel = next href="?page=2">', HOME[:-12], HOME.replace("2026", "2999"), HOME.replace("$80", ""), HOME.replace("UPDATE", "")):
            fetch.side_effect = replies(SAMPLE, bad)
            assert invoke()[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = replies(SAMPLE, exc)
            code, error = invoke()
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: stop lists, fare and update")
    code, data = invoke()
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["total"] == 10 and data["meta"]["notice_date"]
    print("[PASS] live coach timetable and pickup notice")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
