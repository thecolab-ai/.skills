#!/usr/bin/env python3
"""Offline archive integrity, filters and upstream failures."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
import zipfile
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, archive, fixture
from contract_test import audit_skill

URL = cli.ROOT + "bbl_json.zip"


def check(*args, expected=0, raw=None, failure=None, final=URL):
    reply = (archive() if raw is None else raw, "application/zip", final)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main(["bbl", *args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data.get("error")
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    check(expected=6, raw=archive([]))
    future = deepcopy(SAMPLE["matches"])
    future[0][0] = future[0][0].replace("2026-12-21", "2099-12-21")
    future[0][1]["info"].update(dates=["2099-12-21"], season="2099/00")
    assert check(raw=archive(future))["meta"]["skipped"] == ["1545505"]
    check(expected=6, raw=archive(future[:1]))
    missing = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(archive())) as src, zipfile.ZipFile(missing, "w") as dst:
        for name in src.namelist():
            if name != "1545505.json":
                dst.writestr(name, src.read(name))
    assert check(raw=missing.getvalue())["meta"]["skipped"] == ["1545505"]
    awards = deepcopy(SAMPLE["matches"])
    awards[0][1]["info"]["player_of_match"] = ["A Example", "B Example"]
    rows = check("--season", "2026–27", "--team", "‘Brīsbane–Heat’", raw=archive(awards))["results"]
    assert len(rows) == 1 and rows[0]["player_of_match"] == ["A Example", "B Example"]
    assert check("--season", "2025-26")["results"][0]["player_of_match"] is None
    audit = audit_skill(Path(__file__).parents[1])
    assert audit["ok"], audit
    fixture()
    data = check("--team", " siXers ", "--season", "2019/20")
    assert data["meta"]["returned"] == 1 and data["meta"]["total"] == 4
    assert data["results"][0]["match_id"] == "1195586"
    assert check("--season", "2026/27")["meta"]["returned"] == 2
    for args in [("--season", "2026"), ("--season", "2026 -/ 27"), ("--season", "2026 27"),
                 ("--team", " "), ("--team", "Auckland"), ("--season", "2030/31")]:
        check(*args, expected=2)
    for raw in [b"", archive()[:-40]]:
        check(expected=6, raw=raw)
    for field, value in [("season", "2019/20"), ("season", "2026/29"),
                         ("dates", ["2020-01-01"]), ("teams", ["A", "B"]), ("venue", ""),
                         ("outcome", {"winner": "Brisbane Heat", "by": {"runs": 0}}),
                         ("outcome", {"result": "tie", "eliminator": "Other"}), ("gender", "female")]:
        records = deepcopy(SAMPLE["matches"])
        records[0][1]["info"][field] = value
        m = check(raw=archive(records))["meta"]
        assert m["partial"] and m["total"] == 4 and m["returned"] == 3
        assert m["skipped_count"] == 1 and m["skipped"] == ["1545505"]
        assert check("--team", "Heat", expected=6, raw=archive(records))["meta"]["skipped_count"] == 1
        check(expected=6, raw=archive(records[:1]))
    check(expected=6, final=cli.ROOT)
    check(expected=4, failure=cli.nzfetch.Blocked("403"))
    check(expected=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="15"))
    assert limited["error"]["retry_after"] == "15"
    print(json.dumps(audit))
