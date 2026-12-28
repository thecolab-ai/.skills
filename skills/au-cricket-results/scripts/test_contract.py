#!/usr/bin/env python3
"""Assemble small team archives from trimmed Cricsheet match files."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
ITEMS = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


def sample(gender="male", change=None, count=2):
    out = io.BytesIO()
    header = f"archive contains {count} Australia matches of all types."
    if gender == "male":
        header += " A further 7 matches have\nbeen withheld"
    with zipfile.ZipFile(out, "w") as z:
        for key, item in ITEMS.items():
            a = item["info"]
            if a["gender"] != gender:
                continue
            header += "\n" + " - ".join([a["dates"][0], "international", a["match_type"],
                                         gender, key, " vs ".join(a["teams"])])
            body = json.dumps(item)
            if change and key == "1528712":
                body = change(body)
            if body is not None:
                z.writestr(key + ".json", body)
        z.writestr("README.txt", header)
        z.writestr("LICENSE.txt", "Open Data Commons Attribution License")
    return out.getvalue()


def run(*args, raw=None, code=0, final=None):
    url = cli.BASE + f"australia_{cli.TEAMS[args[0]]}_json.zip"
    out = io.StringIO()
    response = raw if isinstance(raw, Exception) else (raw if raw is not None else sample(), "application/zip", final or url)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[response]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE) and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    data = run("men", "--year", "2026", "--type", "Test", "--opponent", "new zealand", "--limit", "1")
    assert data["meta"]["next_offset"] == 1 and data["meta"]["total"] == 2
    assert data["meta"]["withheld_in_archive"] == 7 and data["meta"]["partial"]
    assert data["results"][0]["outcome"] == {"winner": "New Zealand", "by": {"runs": 77}}
    assert run("men", "--opponent", "nz")["meta"]["total"] == 2
    event = {"name": "Men's Cup", "stage": "Final", "match_number": 3, "sub_name": "A Tour"}
    with patch.dict(ITEMS["1528712"]["info"], event=event, player_of_match=["A Example"]):
        for term in ("Mēn’s–Cup", "final", "A Tour"):
            selected = run("men", "--event", term)
            assert selected["meta"]["missing_event_ids"] == ["1528711"]
            match, = selected["results"]
            assert match["event"] == event and match["player_of_match"] == ["A Example"]
        run("men", "--event", " ’ ", code=2)
        run("men", "--event", "other", code=6)
        event["stage"] = "Semi-final"
        with patch.dict(ITEMS["1528711"]["info"], event=event):
            run("men", "--event", "final", code=2)
            for bad in ({"stage": ["Final"]}, {"sub_name": {"text": "Final"}}):
                with patch.dict(ITEMS["1528712"]["info"], event={"name": "Cup", **bad}):
                    miss = run("men", "--event", "final", code=6)
                    assert miss["meta"]["missing_event_ids"] == ["1528712"]
                    assert run("men")["meta"]["returned"] == 2
    assert run("women", "--type", "T20", raw=sample("female"))["meta"]["total"] == 1
    data = run("men", "--offset", "1")
    assert data["results"][0]["event"] is None and data["results"][0]["player_of_match"] is None
    assert data["meta"]["paging_complete"] and data["results"][0]["outcome"] == {"result": "draw"}
    data = run("women", raw=sample("female"))
    assert not data["meta"]["partial"] and data["results"][0]["outcome"] == {"result": "no result"}
    assert data["results"][1]["outcome"] == {"result": "tie", "eliminator": "India"}
    assert run("women", "--type", "t20i", raw=sample("female"))["meta"]["returned"] == 1


def hostile():
    for field, value in (("--opponent", "zzz"), ("--type", "ipl"), ("--opponent", ""), ("--year", "all"),
                         ("--offset", "-1"), ("--limit", "101"), ("--offset", "2")):
        run("men", field, value, code=2)
    for raw in (b"", b"denied", sample()[:-30], sample(count=3), sample("female")):
        run("men", raw=raw, code=6)
    for change in (lambda s: None, lambda s: "{", lambda s: s.replace("77", "0"),
                   lambda s: s.replace("New Zealand", "England"), lambda s: s.replace("2026-12-17", "2026-12-33"),
                   lambda s: s.replace('"winner"', '"result": "tie", "winner"')):
        data = run("men", raw=sample(change=change))
        assert data["meta"]["skipped"][0]["match_id"] == "1528712"
        assert data["results"][0]["match_id"] == "1528711" and data["meta"]["returned"] == 1
    data = run("men", raw=sample(change=lambda s: s.replace("Adelaide Oval", "")))
    assert data["results"][0]["venue"] is None
    run("men", raw=cli.nzfetch.Blocked("403"), code=4)
    run("men", raw=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
    assert run("men", raw=limited, code=4)["error"]["retry_after"] == "20"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    with patch.dict(ITEMS, clear=True):
        blank = sample(count=0)
    run("men", raw=blank, code=6)
    run("men", "--offset", "1", raw=blank, code=6)
    run("men", final=cli.BASE + "australia_female_json.zip", code=6)
    run("men", raw=sample(count=0), code=6)


if __name__ == "__main__":
    check_empty()
    report = audit_skill(ROOT)
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
