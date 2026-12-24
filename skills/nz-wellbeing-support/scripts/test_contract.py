#!/usr/bin/env python3
"""Offline checks for embedded feature collection, local pages and errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import BODY, fixture


def invoke(code, args=(), body=BODY, error=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", return_value=body, side_effect=error):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"] == cli.URL
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check():
    fixture()
    for term in ("K’aute", "K‘aute", "Kʼaute"):
        match = invoke(0, ["--search", term], body=BODY.replace("Example", "K'aute"))
        assert "K'aute" in match["results"][0]["name"]
    result = invoke(0, ["--type", "youth", "--search", "maori"])
    assert result["meta"]["paging_complete"] and "outdated" in result["meta"]["notice"]
    assert result["results"][0]["name"] == "Māori & Pacific Example"
    geo = invoke(0, ["--format", "geojson", "--bbox", "175,-39,175.8,-38.1", "--type", "maori"])
    feature, = geo["features"]
    assert geo["type"] == "FeatureCollection" and feature["geometry"]["coordinates"] == [175.8, -38.1]
    assert feature["properties"]["id"] == 3
    absent = BODY.replace("&quot;Phone&quot;: null, ", "", 1)
    assert invoke(0, body=absent)["results"][0]["phone"] is None
    for fmt in ([], ["--format", "geojson"]):
        partial = invoke(0, fmt, BODY.replace("-38.1", "38.1", 1))["meta"]
        assert partial["returned"] == 3 and partial["partial"] and "Example" in str(partial["warnings"])
    duplicate = BODY.replace("&quot;ID&quot;: 2", "&quot;ID&quot;: 1")
    assert invoke(0, body=duplicate)["meta"]["skipped"] == 2
    for old, new in (("</html>", ""), ("</html>", "<a rel='next' href='/2'>2</a></html>"), ("2026", "2099"), ("-38.1", "38.1"), ("Filters", "groups"),
                     ("Pacific", "Unknown"),
                     ("FeatureCollection", "Other"), ("geojson", "json"), ("175.8", "NaN")):
        invoke(6, body=BODY.replace(old, new))
    invoke(6, body="")
    for args in (["--page", "2"], ["--search", " "], ["--search", "unlisted"], ["--type", "unknown"],
                 ["--bbox", "1,2,3,4"], ["--bbox", "NaN,-90,180,90"], ["--bbox", "175,-41,170,-39"]):
        invoke(2, args)
    _, rows = cli.parse(BODY)
    with patch.object(cli, "parse", return_value=("2025-01-01", rows * 6)):
        assert invoke(0)["meta"]["next_page"] == 2
        second = invoke(0, ["--page", "2"])
        assert len(second["results"]) == 4 and second["meta"]["paging_complete"]
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
