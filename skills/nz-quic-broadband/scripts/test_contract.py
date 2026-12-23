#!/usr/bin/env python3
"""Check the fibre plans without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/plans.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    meta = data["meta"]
    assert meta["latest_data"] is None and meta["page_cached_at"] == "2026-12-21 11:47:12"
    assert meta["total"] == meta["returned"] == 6 and meta["gst_included"] and meta["paging_complete"]
    assert data["results"][0] == dict(plan="ALPHA", service="standard", monthly_nzd="51", setup_nzd="20",
                                     download="100Mbps", upload="40Mbps", data="Uncapped")
    rows = invoke("--service", "hyperfibre")["results"]
    assert len(rows) == 3 and rows[2]["monthly_nzd"] == "159.99" and rows[2]["setup_nzd"] == "30"
    assert rows[2]["download"] == rows[2]["upload"] == "4Gbps"
    assert invoke(page=PAGE.split("<!--")[0])["meta"]["page_cached_at"] is None
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE.split("<!--")[0]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--service", "standard"]) == 0
    assert "Plan | Service | Monthly" in out.getvalue() and "ALPHA | standard | 51" in out.getvalue()
    invoke("--service", "unknown", expected=2)
    invoke("--page", "2", expected=2)
    for page in ("", PAGE[:-180], PAGE + PAGE, PAGE.replace("2026", "2024"), PAGE.replace("2026", "2027"),
                 PAGE.replace("include GST", "exclude GST"), PAGE.replace("upload", "download"),
                 PAGE.replace("ALPHA", "BETA"), PAGE.replace("/m", "/wk"),
                 PAGE.replace("$51", "$0"), PAGE.replace("Hyperfibre", "Wireless"),
                 PAGE.replace("$30", ""), PAGE.replace("</h1>", "</h1> first 6 months"),
                 PAGE.replace("1Gbps", "1GB"), PAGE + '<a rel="next">Next</a>'):
        invoke("--service", "standard", page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
