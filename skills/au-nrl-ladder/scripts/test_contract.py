#!/usr/bin/env python3
"""Check round identity, order, totals and error envelopes offline."""
from contextlib import redirect_stdout
from copy import deepcopy
from html import escape
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, feed=None, failure=None, final=None):
    raw = escape(json.dumps(feed))
    page = f'<div id="vue-ladder" q-data="{raw}"></div></html>'
    def reply(url, **kw):
        return page.encode(), "text/html", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure or reply):
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main(["nrlw", "--season", "2024", "--round", "9", *args, "--json"])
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
    payload = deepcopy(SAMPLE)
    teams = payload["positions"]
    for i in range(2, 5):
        stats = teams[0]["stats"].copy()
        if i >= 3:
            stats.update({"wins": 2, "lost": 7, "points": 4, "points for": 156,
                          "points against": 272, "points difference": -116})
        teams.append({"teamNickname": f"Club {i}", "stats": stats})
    response = invoke("--team", "club 3", feed=payload)
    assert response["results"][0]["position"] == 3 and response["meta"]["clubs_listed"] == 4
    hidden = f'<html>Unavailable<!--<div id="vue-ladder" q-data="{escape(json.dumps(payload))}"></div>--></html>'
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (hidden.encode(), "text/html", url)):
        with redirect_stdout(io.StringIO()):
            assert cli.main(["nrlw", "--season", "2024", "--round", "9", "--json"]) == 6
    invoke(feed=payload, final=cli.URL.rstrip("/") + "?round=9&competition=161&season=2024")
    invoke(feed=payload, final=cli.URL + "?competition=161&season=2024", expected=6)
    invoke(feed=payload, final=cli.URL + "?competition=161&season=2024&round=8", expected=6)
    adjusted = deepcopy(payload)
    adjusted["positions"][3]["stats"].update({"points for": 111, "points difference": -161})
    adj_resp = invoke(feed=adjusted)
    assert adj_resp["meta"]["clubs_listed"] == 4 and adj_resp["results"][3]["points_difference"] == -161
    assert "does not sum to zero" in adj_resp["meta"]["notice"]
    invoke("--team", "missing", expected=2, feed=payload)
    invoke("--team", " ", expected=2)
    invoke("--round", "99", expected=2, feed=payload)
    invoke("--season", "2023", expected=2, feed=payload)
    invoke(expected=6, feed={**payload, "positions": None})
    invoke(expected=6, feed={**payload, "next": "page2"})
    invoke(expected=6, feed={**payload, "positions": teams + [teams[0]]})
    broken = deepcopy(payload)
    del broken["positions"][1]["stats"]["points"]
    partial = invoke(feed=broken)
    assert [r["position"] for r in partial["results"]] == [1, 3, 4]
    assert partial["meta"]["clubs_listed"] == 4 and partial["meta"]["skipped"] == 1
    assert partial["meta"]["skipped_rows"] == ["Club 2"] and "Club 2" in partial["meta"]["notice"]
    invoke("--team", "Club 2", expected=6, feed=broken)
    duplicate = deepcopy(broken)
    duplicate["positions"][1]["teamNickname"] = "Clūb 3"
    invoke("--team", "Club 3", expected=6, feed=duplicate)
    invoke(expected=6, feed={**payload, "positions": [None] * 4})
    broken["positions"][1] = None
    assert invoke(feed=broken)["meta"]["skipped_rows"] == ["position 2"]
    assert response["results"][0]["form"] is None
    assert "form and streak" in response["meta"]["notice"]
    named = deepcopy(payload)
    named["positions"][0]["teamNickname"] = "Warriors"
    named["positions"][0]["stats"].update({"home record": "4 - 1", "away record": "3 - 1",
                                            "form": "4 - 1", "streak": "2W"})
    named["positions"][1]["teamNickname"] = "Roosters"
    for query in ("New Zealand Warriors", "NZ Warriors", "‘Wārriors’"):
        row, = invoke("--team", query, feed=named)["results"]
        assert row["team"] == "Warriors" and (row["home_record"], row["away_record"]) == ("4 - 1", "3 - 1")
        assert (row["form"], row["streak"]) == ("4 - 1", "2W")
    assert invoke("--team", "Sȳdney–Roosters", feed=named)["results"][0]["position"] == 2
    invoke("--team", "Sydney", feed=named, expected=2)
    for row in teams:
        row["stats"] = dict.fromkeys(cli.STATS, 0)
    invoke(expected=2, feed=payload)
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


def check_empty():
    empty = {**SAMPLE, "positions": []}
    invoke(expected=6, feed=empty)
    invoke(expected=6, feed={**empty, "next": "page2"})
    invoke(expected=2, feed={**empty, "selectedRoundId": 2})


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    main()
