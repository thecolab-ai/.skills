#!/usr/bin/env python3
"""Offline regression tests for session listings."""
import cli
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

from smoke_test import ROOT, SAMPLE, cli, fixture
from contract_test import audit_skill


def check(source, expected, *args):
    with patch.object(cli, "today", return_value="2026-12-27"), patch.object(cli, "fetch_json") as fetch:
        if isinstance(source, Exception):
            fetch.side_effect = source
        else:
            fetch.return_value = source
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main([*args, "--json"])
        data = json.loads(out.getvalue())
        assert code == expected, data
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith("https://")
        if expected:
            assert data["error"]["code"] == code and not data["results"]
        if source is None:
            fetch.assert_not_called()
        return data


def check_titles_and_credits():
    movies = json.loads(SAMPLE)
    movies[0].update(title="Māui’s Voyage: Part Three (2027)", cast=[" A. Actor ", "B. Actor"],
                     director={"url": "sample-film", "director": ["C. Director"], "sessionTimes": []})
    movies[1].update(title="Light & Sound", director={"url": "other", "director": ["Wrong film"]}, cast=[{}])
    data = check(movies, 0, "vic", "--film", "Mauis Voyage–Part Three", "--date", "2026-12-27")
    row, = data["results"]
    assert row["title"] == movies[0]["title"] and row["directors"] == ["C. Director"]
    assert row["cast"] == ["A. Actor", "B. Actor"] and data["meta"]["total"] == 3
    other, = check(movies, 0, "academy", "--film", "Light and Sound")["results"]
    assert other["directors"] is None and other["cast"] is None
    check(None, 2, "academy", "--film", "’")
    check(movies, 2, "academy", "--film", "(:)")
    with patch.object(cli, "fetch_json", return_value=movies), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["vic"]) == 0
    assert out.getvalue().count("C. Director") == 1 and "A. Actor, B. Actor" in out.getvalue()
    assert "Wrong film" not in out.getvalue()
    movies[1]["director"] = ["D. Director"]
    assert check(movies, 0, "vic", "--film", "Light & Sound")["results"][0]["directors"] == ["D. Director"]


def checks():
    check_titles_and_credits()
    movies = json.loads(SAMPLE)
    movies[0]["title"] = "Inland Empire (2006)"
    movies[1]["title"] = "Light & Sound: Part Two?!"
    for fragment in ("&", ":", "?!", "Light and Sound Part Two"):
        data = check(movies, 0, "academy", "--film", fragment)
        assert [r["title"] for r in data["results"]] == [movies[1]["title"]]
    assert check(movies, 0, "academy", "--film", "and")["meta"]["returned"] == 3
    check([], 6, "vic")
    url = "https://" + cli.CINEMAS["vic"][0] + "/api/movie/playing-now"
    for final, status in ((url + "/", 0), (url.replace("playing-now", "upcoming"), 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(SAMPLE.encode(), "", final)):
            assert cli.lookup(["vic"]).get("error", {}).get("code", 0) == status
    movies = json.loads(SAMPLE)
    movies[0]["sessionTimes"] = []
    partial = check(movies, 0, "vic")
    assert partial["results"] and partial["meta"]["skipped"] == ["Sample Film"]
    assert "No sessions listed for Sample Film" in partial["meta"]["warning"]
    check(movies, 6, "vic", "--film", "Sample")
    check(movies[:1], 6, "vic")
    fixture()
    old = check(json.loads(SAMPLE.replace("2026", "2025")), 0, "vic")
    assert "expired" in old["meta"]["warning"]
    source = json.loads(SAMPLE)
    for cinema, (host, _) in cli.CINEMAS.items():
        data = check(source, 0, cinema, "--date", "2026-12-27", "--film", "sAMpLe")
        meta = data["meta"]
        assert meta["returned"] == 1 and meta["total"] == 3 and not meta["partial"]
        assert meta["paging_complete"] and meta["timezone"] == "Pacific/Auckland"
        assert meta["source_url"] == f"https://{host}/api/movie/playing-now"
        assert data["results"][0]["title"] == "Sample Film"
    for args in (("bad",), ("vic", "--date", "2026-02-29"), ("academy", "--film", " ")):
        check(None, 2, *args)
    check(source, 2, "cathay", "--film", "absent")
    for old, new in (("12:45pm", "13:45pm"), ("12:45pm", "12:60pm"), ("2026-12-27", "2026-02-31"),
                     ("isSoldOut", "sold"), ("false", '"false"'), ("description", "other")):
        bad = json.loads(SAMPLE.replace(old, new, 1))
        data = check(bad, 0, "vic")
        assert data["meta"]["partial"] and data["meta"]["skipped"] == ["Sample Film (session 1)"]
        assert len(data["results"]) == 2
        empty = check(bad, 6, "vic", "--film", "Sample", "--date", "2026-12-27")
        assert empty["meta"]["partial"] and empty["meta"]["skipped_count"] == 1
    duplicate = check(json.loads(SAMPLE.replace("test2", "test1")), 0, "vic")
    assert duplicate["meta"]["skipped_count"] == 2 and duplicate["meta"]["total"] == 1
    for bad in ({"next": 2, "items": source}, {},
                json.loads(SAMPLE.replace("sessionTimes", "times"))):
        check(bad, 6, "academy")
    source[0]["url"] = "../other"
    assert check(source, 0, "vic")["meta"]["skipped"] == ["Sample Film"]
    check(cli.nzfetch.FetchError("timeout"), 5, "vic")
    check(cli.nzfetch.Blocked("403"), 4, "academy")
    limited = cli.nzfetch.RateLimited("429", retry_after="120")
    assert check(limited, 4, "cathay")["error"]["retry_after"] == "120"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


from datetime import datetime as DateTime, timezone as UTCZone
assert DateTime(2026, 12, 31, 11, tzinfo=UTCZone.utc).astimezone(cli.NZ).isoformat() == "2027-01-01T00:00:00+13:00"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
