#!/usr/bin/env python3
"""Check SES local area selection and published guides."""
import contextlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / "tests/fixtures/index.xml").read_text(encoding="utf-8")
HTML = (ROOT / "tests/fixtures/local.html").read_text(encoding="utf-8")


def invoke(area="Sample City", index=INDEX, page=HTML):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli, "fetch", side_effect=[index, page]) as fetch, \
            contextlib.redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        code = cli.main([area, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.ROOT)
    assert code == data.get("error", {}).get("code", 0)
    if code:
        assert data["results"] == []
    else:
        assert [c.args[0] for c in fetch.call_args_list] == [cli.INDEX, cli.PREFIX + "sample-city"]
    return code, data


def fixture_checks():
    code, data = invoke("CITY")
    assert code == 0 and data["meta"]["latest_data"] == "2026-09-17T20:00:01+10:00"
    assert data["meta"]["total"] == 2 and data["meta"]["document_dates"] is None
    local, regional = data["results"]
    assert local["url"] == cli.ROOT + "/sites/default/files/sample.pdf"
    assert regional["title"] == "Sample plan"
    assert invoke()[0] == 0


if __name__ == "__main__":
    fixture_checks()
    print("[PASS] fixture")
    data = cli.lookup(["Ballina"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live network error:", data["error"]["message"])
        raise SystemExit(0)
    if "error" in data:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(data["error"]["code"])
    assert data["results"] and len(data["results"]) == data["meta"]["total"]
    print("[PASS] live", data["meta"]["local_pages"], data["meta"]["total"], [r["title"] for r in data["results"][:3]])
