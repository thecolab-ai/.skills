#!/usr/bin/env python3
"""Offline checks for daily bus labels, counts and pagination and errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import BODY, fixture, responses


def invoke(code, args=("--route","D080215"), body=BODY, error=None, redirect=lambda url: url):
    out = io.StringIO()
    replies = responses(json.loads(body), redirect)
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", side_effect=error or replies):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"] == cli.URL
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check():
    fixture()
    args = ["--route", "d010107"]
    result = invoke(0, args)
    assert [r["direction"] for r in result["results"]] == ["AM", "PM"]
    assert result["meta"]["listed"] == 4 and result["meta"]["paging_complete"]
    assert invoke(0, ["--school", "kāitaia"])["meta"]["total"] == 2
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        assert cli.run(["--route", "D08021⁵"]).get("error", {}).get("code") == 2
        fetch.assert_not_called()
    for old, new in (("Schools_on_Route", "Missing"), ("Daily Bus", "Other"), ("Active", "Inactive"),
                     ("1797818350075", "9999999999999"), ("35563", "35562"), ("D010107 PM", "D010107 AM"),
                     ('"count": 4', '"count": 3'), ('"count": 4', '"count": 0')):
        invoke(6, args, BODY.replace(old, new))
    for bad in ([], ["--route", "no"], ["--route", "D000000"], ["--school", "absent"], args + ["--page", "2"]):
        invoke(2, bad)
    info, count, batch = json.loads(BODY)
    batch["features"][0]["attributes"]["Total_Kilometers"] = 10 ** 400
    odd = invoke(0, body=json.dumps([info, count, batch]))
    assert odd["results"][0]["total_km"] is None and not odd["meta"]["skipped"]
    invoke(6, args, json.dumps([info, count, dict(batch, next="more")]))
    info["maxRecordCount"] = 2
    first = dict(features=batch["features"][:2], exceededTransferLimit=True)
    second = dict(features=batch["features"][2:])
    with patch.object(cli, "PAGE", 1):
        split = json.dumps([info, count, first, second])
        assert invoke(0, args, split)["meta"]["next_page"] == 2
        end = invoke(0, args + ["--page", "2"], split)
        assert end["results"][0]["direction"] == "PM" and end["meta"]["paging_complete"]
    invoke(6, args, split, redirect=lambda url: url.replace("resultOffset=2", "resultOffset=0"))
    invoke(6, args, json.dumps([info, count, first, {"features": []}]))
    first["features"][0]["attributes"].update(Head_School="Example High", Region="Example",
                                              Total_Kilometers=15.61)
    first["features"][1]["attributes"]["Schools_on_Route"] = None
    partial = json.dumps([info, count, first, second])
    data = invoke(0, ["--route", "“d–080 215”"], partial)
    row, = data["results"]
    assert (row["region"], row["head_school"], row["total_km"]) == ("Example", "Example High", 15.61)
    assert all(field in cli.FIELDS.split(",") for field in ("Head_School", "Region", "Total_Kilometers"))
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
    assert data["meta"]["listed"] == 4 and "D140308" in data["meta"]["skipped"][0]
    assert invoke(6, ["--route", "D140308"], partial)["meta"]["skipped_count"] == 1
    assert invoke(0, args, partial)["meta"]["total"] == 2
    assert invoke(0, args, BODY.replace("D080215 AM", "D080215 NA"))["meta"]["partial"]
    first["features"][0]["attributes"].update(Region=1, Head_School="", Total_Kilometers=-5)
    unknown, = invoke(0, body=json.dumps([info, count, first, second]))["results"]
    assert unknown["total_km"] is unknown["region"] is unknown["head_school"] is None
    del first["features"][0]["attributes"]["OBJECTID"]
    assert "D080215" in invoke(0, args, json.dumps([info, count, first, second]))["meta"]["skipped"][0]
    first["features"][0] = None
    assert invoke(0, args, json.dumps([info, count, first, second]))["meta"]["skipped_count"] == 2
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", side_effect=responses(json.loads(partial))):
        assert cli.main(["--route", "D080215"]) == 0
    assert all(v in out.getvalue() for v in ("15.61 km", "Example High", "Skipped 1", "D140308"))
    first["exceededTransferLimit"] = False
    invoke(6, args, json.dumps([info, count, first, second]))
    invoke(6, args, '[{"error": {}}]')
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


def check_empty():
    files = Path(__file__).resolve().parents[1] / "tests/fixtures"
    empty = [json.loads(BODY)[0], json.loads((files / "empty-count.json").read_text()),
             json.loads((files / "empty-page.json").read_text())]
    args = ["--school", "Kaitaia"]
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=responses(empty)), redirect_stdout(out):
            assert cli.main([*args, *flags]) == 0, out.getvalue()[:300]
        text = out.getvalue()
        assert "no routes listed" in text.lower(), text[:300]
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["retrieved_at"] and data["meta"]["source_url"]
    invoke(0, args, json.dumps(empty), redirect=lambda url: url.replace("+", "%20").replace("?", "/?"))
    invoke(6, args, json.dumps(empty), redirect=lambda url: url.split("&where=")[0])
    invoke(6, args, json.dumps([*empty[:2], {"features": []}]))
    invoke(6, args, json.dumps([empty[0], {"count": 0, "next": "more"}, empty[2]]))
    invoke(2, [*args, "--page", "2"], json.dumps(empty))
    invoke(6, args, json.dumps([*empty[:2], dict(empty[2], exceededTransferLimit=True)]))


def check_api_errors():
    from io import StringIO

    def response(url, **options):
        body = {"error": {"code": status, "message": "Service error", "details": []}}
        return json.dumps(body).encode(), "application/json", url

    for status, expected in ((429, 4), (403, 4), (503, 5), (400, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response), redirect_stdout(StringIO()) as out:
            assert cli.main(["--route", "D080215", "--json"]) == expected, out.getvalue()
        assert json.loads(out.getvalue())["error"]["code"] == expected


if __name__ == "__main__":
    check_api_errors()
    check_empty()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
