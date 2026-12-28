#!/usr/bin/env python3
"""Offline results, missing fields and filtering."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, feed=SAMPLE, failure=None, final=cli.ROOT + "seas/2026.html"):
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(feed.encode(), "text/html", final), side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main(["2026", *args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    invoke(feed=SAMPLE.replace("</html>", "<a rel = next href='?page=2'>Next</a></html>"), expected=6)
    invoke(feed="", expected=6)
    invoke(feed="2026 Season Scores and Results</h1></html>", expected=6)
    invoke(final=cli.ROOT + "seas/season_idx.html", expected=6)
    data = invoke("--finals", "--team", "brisbane lions")
    assert data["meta"]["listed"] == 2 and data["meta"]["total_matches"] == 1
    assert data["results"][0]["teams"][0]["team"] == "Fremantle"
    assert invoke("--tables-round", "1")["results"][0]["venue"] == "S.C.G."
    no_crowd = SAMPLE.replace("<b>Att: </b>40,372 ", "")
    assert invoke("--date", "2026-03-05", feed=no_crowd)["results"][0]["attendance"] is None
    extra = SAMPLE.replace("20.12", "18.10 (20.12)", 1)
    extra_row = invoke("--date", "2026-03-05", feed=extra)["results"][0]
    assert extra_row["teams"][0]["goals"] == 20 and extra_row["teams"][0]["behinds"] == 12
    assert extra_row["teams"][0]["points"] == 132
    assert extra_row["teams"][0]["quarter_scores"] == ["0.3", "2.6", "14.9", "18.10"]
    assert extra_row["teams"][0]["extra_time_scores"] == ["20.12"]
    assert extra_row["result_label"] == "Sydney won by 63 pts"
    first = SAMPLE[SAMPLE.index("<table> <tr>"):SAMPLE.index("<table><b>Grand Final")]
    repeated = invoke(feed=SAMPLE.replace(first, first * 2))
    assert repeated["meta"]["skipped"] == ["Round 1, game 2 on page"]
    assert repeated["meta"]["listed"] == 3 and repeated["meta"]["returned"] == 2
    conflict = SAMPLE.replace(first, first + first.replace("40,372", "42,372"))
    assert invoke(feed=conflict)["results"] == data["results"]
    assert invoke(feed=conflict)["meta"]["skipped_count"] == 2
    invoke("--team", "Sydney", feed=conflict, expected=6)
    invoke(feed=SAMPLE.replace("Grand Final", "Gr�nd Final"), expected=6)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
            extra.encode(), "text/html", cli.ROOT + "seas/2026.html")), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["2026", "--tables-round", "1"]) == 0
    assert "Sydney won by 63 pts" in out.getvalue() and "Extra time 20.12" in out.getvalue()
    assert invoke("--team", "“Brīsbane”")["results"] == data["results"]
    for name in ("Brisbane Bears", "Greater Western Sydney"):
        team = "Brisbane" if "Bears" in name else "GWS"
        game, = invoke("--team", team, feed=SAMPLE.replace("Brisbane Lions", "Geelong").replace("Sydney", name))["results"]
        assert game["teams"][0]["team"] == name
    for args in [("--team", "Unknown"), ("--date", "2025-10-10"), ("--date", "2026-01-01"),
                 ("--finals", "--team", "Sydney")]:
        invoke(*args, expected=2)
    for old, new in [("20.12", "20.11"), ("Match stats", "Stats"), ("20.12", "18.10 (20.12"),
                     ("05-Mar-2026", "05-Mar-2024"), ("Sydney", "Syd�ey"),
                     ("<tt>", "<span>"), ("Venue:", "Ground:")]:
        bad = SAMPLE.replace(old, new, 1)
        partial = invoke(feed=bad)
        assert partial["results"] == data["results"]
        meta = partial["meta"]
        assert meta["listed"] == 2 and meta["partial"] and meta["skipped_count"] == 1
        assert meta["skipped"] == ["Round 1, game 1 on page"]
        invoke("--tables-round", "1", feed=bad, expected=6)
    for old, new in [("</html>", ""), ("<tt>", "<span>"), ("Match stats", "Stats"),
                     ("</html>", '<a rel="next"></a></html>')]:
        invoke(feed=SAMPLE.replace(old, new), expected=6)
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

if __name__ == "__main__":
    main()
