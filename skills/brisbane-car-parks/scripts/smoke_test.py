#!/usr/bin/env python3
"""Check both car parks offline and one live council page."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def fixture_page():
    sections = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    return "<h3>How to pay for parking</h3>".join(sections + [
        "<h2>Terms</h2>A parking fee is payable each time a vehicle enters here.</html>"])


def exercise_fixtures():
    source = fixture_page()

    def run(code, park="king-george", data=source, error=None, final=cli.SOURCE):
        output = io.StringIO()
        reply = data.encode(), "text/html", final
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=error), redirect_stdout(output):
            assert cli.main([park, "--json"]) == code, output.getvalue()
        result = json.loads(output.getvalue())
        assert result["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not result["results"] and result["error"]["code"] == code
        return result

    run(6, final=cli.SOURCE + "/archive")
    run(0, final=cli.SOURCE + "/")
    square = run(0)
    assert square["meta"]["total"] == 6 and square["meta"]["effective_date"] is None
    assert square["results"][0]["rows"][0][1] == "$28"
    assert "$50" in square["results"][2]["conditions"]
    assert "Good Friday" in square["meta"]["hours_and_access"]
    wickham = run(0, "wickham")
    assert wickham["meta"]["height_limit"] == "1.93 metres"
    assert wickham["results"][0]["rows"][0][1] == "$26"
    assert wickham["results"][2]["rows"][0][1] == "$6 entry"
    assert "Overnight" in wickham["results"][2]["conditions"]
    run(2, "airport")
    for bad in ("", source[:-10], source + source, source.replace("after-hours release fee", ""),
                source.replace("Flat rate", "Band"), source.replace("<tr>", "", 1)):
        run(6, data=bad)
    for withdrawn in ("<del>$28</del>", "<s>$28</s>", '<span hidden>$28</span>'):
        damaged = run(0, data=source.replace("$28", withdrawn, 1))
        assert damaged["meta"]["skipped_count"] == 1 and len(damaged["results"][0]["rows"]) == 13
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"


if __name__ == "__main__":
    exercise_fixtures()
    print("[PASS] fixture park rates, conditions and skipped prices")
    try:
        data = cli.lookup("king-george")
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert data["meta"]["total"] == len(data["results"]) == 6
        assert data["meta"]["payment"] and data["meta"]["features"]
        print("[PASS] live", data["meta"]["park"], data["meta"]["total"], "tables, payment and features")
