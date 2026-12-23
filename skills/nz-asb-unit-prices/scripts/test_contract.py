#!/usr/bin/env python3
"""Check the ASB price tables without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/kiwisaver.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] in [s[0] for s in cli.SOURCES.values()] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    meta = data["meta"]
    assert meta["default_form_date"] == "2026-12-24" and meta["latest_data"] == "2026-12-21"
    assert meta["total"] == meta["returned"] == 7 and meta["paging_complete"] and meta["partial"]
    assert data["results"][0]["sell_price"] == "2.1200"
    zero = data["results"][-1]
    assert zero["raw_sell_price"] == "0.0000" and zero["sell_price"] is None
    assert zero["warnings"] == ["stale", "zero displayed"]
    other = (ROOT / "tests/fixtures/investment.html").read_text(encoding="utf-8")
    funds = invoke("--scheme", "investment", page=other)
    assert funds["meta"]["partial"] and "latest_data" not in funds["meta"]
    assert len(funds["results"]) == 8 and all(r["price_date"] is None for r in funds["results"])
    assert funds["results"][-1]["fund"] == "Example H Fund"
    invoke("--scheme", "investment", page=other.replace("Sell Price", "Buy Price"), expected=6)
    invoke("--scheme", "unknown", expected=2)
    invoke("--page", "2", expected=2)
    for page in ("", PAGE[:-25], PAGE + PAGE, PAGE.replace("2026", "2024"),
                 PAGE.replace("21 Dec 2026", "", 1), PAGE.replace("21 Dec 2026", ""),
                 PAGE.replace("21 Dec", "21 Jan"), PAGE.replace("21 Dec", "31 Dec"),
                 PAGE.replace("Sell price", "Buy price"), PAGE.replace("2.1200", "-"),
                 PAGE.replace("Example A", "Example B"), PAGE.replace("<td>", "", 1),
                 PAGE + '<a rel="next">Next</a>'):
        invoke(page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
