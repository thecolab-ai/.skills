#!/usr/bin/env python3
"""Check fare conditions, expiry and failure handling."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/lunch.html").read_text()
TERMS = ("<li><p>All visitors must have a ticket</p></li><li><p>All visitors under the age of 14</p></li>"
         "<li><p>Fare types selected</p></li></html>")


def invoke(tour):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([tour, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_text") as fetch, patch.object(cli.nztime, "now") as now:
        now.return_value = datetime(2028, 3, 31)
        assert invoke("other")[0] == 2 and not fetch.called
        fetch.side_effect = [SAMPLE, TERMS]
        code, data = invoke("lunch")
        adult, youth, child = data["results"]
        assert not code and adult["price"] == "$170.00" and adult["valid_until"] == "2028-03-31"
        assert youth["price"] == "$105.00" and "14 years" in youth["conditions"]
        assert child["price"] == "FREE" and not child["valid_until"]
        assert "age 14" in data["meta"]["notice"] and data["meta"]["total"] == 3
        for broken in ("", SAMPLE[:-15], SAMPLE * 2, SAMPLE.replace("price", "new"),
                       SAMPLE.replace("YOUTH", "NEW"), SAMPLE.replace("c-tooltip__content", "lost"),
                       SAMPLE.replace("$105.00", "$0"), SAMPLE.replace("tourmealcombo", "matamata"),
                       SAMPLE.replace("<h1>", '<a rel="next"><h1>'),
                       SAMPLE.replace("<h1>", "<a class='next' href='?page=2'>&gt;</a><h1>")):
            fetch.side_effect = [broken, TERMS]
            assert invoke("lunch")[0] == 6
        fetch.side_effect = [SAMPLE, ""]
        assert invoke("lunch")[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke("lunch")
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: conditions, expired rates, damaged and blocked pages")
    code, data = invoke("matamata")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
    elif code:
        print(f"[FAIL] live: {data['error']['message']}")
        raise SystemExit(code)
    else:
        assert len(data["results"]) == 4 and len(data["meta"]["ticket_terms"]) == 4
        print("[PASS] live Matamata prices and family terms")
