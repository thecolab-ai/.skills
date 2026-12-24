#!/usr/bin/env python3
"""Check reduced register data, missing fields, clock parsing and failures."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/register.html").read_text(encoding="utf-8")


def run(args=(), code=0, source=PAGE):
    output = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[source]), redirect_stdout(output):
        clock.now.return_value = datetime(2026, 12, 24)
        assert cli.main([*args, "--json"]) == code
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    assert "omitted-" not in output.getvalue()
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["total"] == 3 and data["meta"]["paging_complete"]
        assert data["meta"]["matched"] == len(data["results"])
    return data


def checks():
    m = run(["--breed", "mastiff", "--colour", "BLACK"])
    assert [r["impound_id"] for r in m["results"]] == ["10001", "10002"]
    assert m["results"][0]["age"] is None and m["results"][0]["desexed"] is None
    assert m["meta"]["latest_data"] == "2026-12-18T12:00"
    dog, = run(["--colour", "tan"])["results"]
    assert dog["colour"] == "Black & Tan" and dog["desexed"] == "NO"
    assert run(source=PAGE.replace("12:00p.m.", "12:00a.m."))["meta"]["latest_data"].endswith("T00:00")
    run(["--breed", "unknown"], 2)
    run(["--colour", " "], 2)
    for bad in ("", PAGE[:-12], PAGE.replace("<td>Black</td>", ""), PAGE.replace("10002", "10001"),
                PAGE.replace("2026", "2027"), PAGE.replace("Colour", "Other"), PAGE.replace("p.m.", ""),
                PAGE.replace("</html>", '<a rel="next">Next</a></html>')):
        run(code=6, source=bad)
    run(code=4, source=cli.nzfetch.Blocked("403"))
    run(code=5, source=cli.nzfetch.FetchError("timeout"))
    err = run(code=4, source=cli.nzfetch.RateLimited("429", retry_after="30"))
    assert err["error"]["retry_after"] == "30"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
