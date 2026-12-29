#!/usr/bin/env python3
"""Exercise the published table shape then check all live rates."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

LINES = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
PAGE = "\n".join(LINES)


def call(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixture():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        code, data = call()
    assert not code and not data["meta"]["partial"]
    drive, pre, saver = data["results"]
    assert drive["option"] == "Terminal Drive Up" and drive["rates"][0]["price"] == "Free"
    assert pre["rates"][1]["price"] == "$167.50" and pre["walk"] == "2 minute walk"
    assert [r["price"] for r in saver["rates"]] == ["N/A", "$152.10", "$16.90"]
    assert "Six-day" in data["meta"]["warnings"][-1]


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture free and paid bands")
    code, data = call()
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert code == 0 and not data["meta"]["partial"], data.get("error", data["meta"])
        assert data["results"] and all(p["rates"] for p in data["results"])
        print("[PASS] live", len(data["results"]), "options")
