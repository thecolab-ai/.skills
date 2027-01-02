#!/usr/bin/env python3
"""Exercise the published table shape then check all live rates."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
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
    with (
        patch.object(cli, "datetime", wraps=datetime) as clock,
        patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", cli.URL)),
    ):
        clock.now.return_value = datetime(2026, 12, 1, tzinfo=timezone.utc)
        code, data = call()
    assert not code and not data["meta"]["partial"]
    valet, saver = data["results"]
    assert valet["car_park"] == "Valet" and valet["rates"][0]["price"] == "$47"
    assert saver["car_park"] == "Saver"
    assert [r["price"] for r in saver["rates"]] == ["FREE", "$5", "$16"]


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture free and paid bands")
    code, data = call()
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert code == 0 and not data["meta"]["partial"], data.get("error", data["meta"])
        assert data["results"] and all(p["rates"] for p in data["results"])
        print("[PASS] live", len(data["results"]), "car parks")
