#!/usr/bin/env python3
"""Check both fixture representations using synthetic names and results."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/preview.html").read_text()
FEED = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PREVIEW = cli.ROOT + "/results/aleague-women-2025"
FEED_URL = cli.ROOT + "/feed/json/aleague-women-2025"


def run(*args, page=PAGE, feed=FEED, code=0, preview_url=PREVIEW, feed_url=FEED_URL):
    out = io.StringIO()
    replies = [page if isinstance(page, Exception) else (page.encode(), "text/html", preview_url),
               feed if isinstance(feed, Exception) else (json.dumps(feed).encode(), "application/json", feed_url)]
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
        assert cli.main(["women", "2025", *args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    data = run()
    assert data["meta"]["total"] == 3 and data["meta"]["partial"]
    first, second, last = data["results"]
    assert first["listed_winner"] == "Draw" and first["home_goals"] == 0
    assert first["sydney"] == "2025-11-15T16:00:00+11:00" and first["auckland"].endswith("+13:00")
    assert second["ground"] is second["sydney"] is second["listed_winner"] is None
    assert second["issues"] and second["away_goals"] is None
    assert last["auckland"] == "2026-05-10T21:30:00+12:00" and last["sydney"].endswith("+10:00")
    assert last["round_label"] == "Grand Final" and last["listed_winner"] == "East"
    assert run("--team", "eaST")["results"] == [first, last]
    assert not run("--round", "1")["meta"]["partial"]
    different = PAGE.replace("<td>1</td>", "<td>13</td>")
    data = run("--round", "1", page=different)
    row, = data["results"]
    assert data["meta"]["partial"] and row["round"] == 1 and row["round_label"] == "13"
    assert row["issues"] and not data["meta"]["skipped"]
    run("--round", "13", page=different, code=2)
    assert run("--round-label", "13", page=different)["results"] == [row]
    assert run("--round-label", "“Grānd–Final”")["results"] == [last]
    run("--round-label", " ’ ", code=2)
    run("--round", "1", "--round-label", "1", code=2)
    feed = [dict(FEED[0], HomeTeam="Sydney"), dict(FEED[1], AwayTeam="Western Sydney Wanderers")]
    page = PAGE.replace("East", "Sydney").replace("North", "Western Sydney Wanderers")
    assert run("--team", "Sȳdney–FC", page=page, feed=feed)["meta"]["returned"] == 1
    assert run("--team", "Sydney", page=page, feed=feed)["meta"]["returned"] == 2
    for stage in ("Semi Finals", "Preliminary Final"):
        data = run("--round", "3", page=PAGE.replace("Grand Final", stage))
        assert data["results"][0]["round_label"] == stage
    conflict = [dict(FEED[0], AwayTeamScore=2, Winner="East"), *FEED[1:]]
    data = run(page=different.replace("0 - 0", "0 - 2"), feed=conflict)
    assert data["meta"]["skipped_count"] == 0 and data["meta"]["returned"] == 3
    disputed = data["results"][0]
    assert disputed["away_goals"] == 2 and disputed["listed_winner"] == "East"
    assert any("conflicts" in issue for issue in disputed["issues"])
    assert "match 1" in run(feed=conflict)["meta"]["skipped"][0]


def hostile():
    conflict = b'[{"RoundNumber": 99,' + json.dumps(FEED).encode()[2:]
    replies = [(PAGE.encode(), "text/html", PREVIEW), (conflict, "application/json", FEED_URL)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
        data = cli.lookup(["women", "2025"])
        assert data["meta"]["skipped_count"] == 1 and data["meta"]["returned"] == 2
    # A duplicate-key object in a nullable field is not a legitimate null.
    nested = json.dumps(FEED).replace('"HomeTeamScore": null', '"HomeTeamScore": {"x":1,"x":2}')
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[replies[0], (nested.encode(), "application/json", FEED_URL)]):
        assert cli.lookup(["women", "2025"])["meta"]["skipped_count"] == 1
    empty = PAGE.split("<tbody>")[0] + "<tbody></tbody>" + PAGE.split("</tbody>")[1]
    run(page=empty, feed=[], code=6)
    run(preview_url=cli.ROOT, code=6)
    run(feed_url=FEED_URL.replace("women", "men"), code=6)
    run(preview_url=PREVIEW + "/", feed_url=FEED_URL + "/")
    run(page=PAGE.replace("</html>", "<a rel='nofollow next' href='more'>Next</a></html>"), code=6)
    run(page=PAGE.replace("</html>", "<link rel='prev' href='?page=1'></html>"), code=6)
    run(page=PAGE.replace("</html>", "<a href='?page=2'>Next</a></html>"), code=6)
    run(page=empty, code=6)
    run(page=empty.replace("</tbody>", "Unavailable</tbody>"), feed=[], code=6)
    for field, query in (("--team", " "), ("--team", "missing"), ("--round", "0"), ("--round", "8")):
        run(field, query, code=2)
    for old, new in (("</html>", ""), ("2025/26", "2024/25"), ("UTC", "local"),
                     ("Date", "Time"), ("</html>", "<a rel='next'></a></html>")):
        run(page=PAGE.replace(old, new), code=6)
    for edit in ({"Winner": "Other"}, {"AwayTeamScore": None}, {"HomeTeamScore": True},
                 {"DateUtc": "2025-13-31 00:00:00Z"}, {"HomeTeam": "West"}, {"MatchNumber": []}):
        data = run(feed=[dict(FEED[0], **edit), *FEED[1:]])
        assert data["meta"]["skipped_count"] == 1 and data["meta"]["returned"] == 2
    assert run(feed=FEED[:-1])["meta"]["coverage_uncertain"]
    assert run(feed=FEED + [dict(FEED[0], MatchNumber=4)])["meta"]["skipped_count"] == 2
    assert run(page=PAGE.replace("0 - 0", "<del>0 - 0</del>"))["meta"]["skipped_count"] == 1
    run("--round", "3", feed=FEED[:-1], code=6)
    run(feed=[], code=6)
    run(page=cli.nzfetch.Blocked("403"), code=4)
    run(feed=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert run(page=limited, code=4)["error"]["retry_after"] == "15"


if __name__ == "__main__":
    import nztime
    assert cli.NZ is nztime.NZ
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    report = audit_skill(ROOT)
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
