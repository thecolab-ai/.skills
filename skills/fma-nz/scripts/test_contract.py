#!/usr/bin/env python3
"""Deterministic repository contract test plus offline --limit checks."""
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

import cli  # noqa: E402
from contract_test import run_contract_test  # noqa: E402

# Synthetic rows in the list markup the parser reads (live capture was HTTP 403).
LIST_HTML = "".join(
    '<li class="search-results-semantic__result-item">'
    f'<h3><a href="/library/warnings-and-alerts/item-{n}/">Item {n}</a></h3>'
    f'<p>Summary {n}</p><span class="search-results-semantic__date">{n} May 2025</span></li>'
    for n in (3, 2, 1)
)
CSV_BODY = "Date,Title,Content\n2025-05-03,A,a\n2025-05-02,B,b\n2025-05-01,C,c\n"


def run_cli(argv, body):
    fetched = []

    def fake_fetch_text(url, **_kw):
        fetched.append(url)
        return body

    out, err = io.StringIO(), io.StringIO()
    with patch.object(sys, "argv", ["cli.py", *argv]), patch.object(cli.nzfetch, "fetch_text", fake_fetch_text), \
            redirect_stdout(out), redirect_stderr(err):
        try:
            code = cli.main()
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue(), fetched


def limit_checks():
    listing = (["warnings", "list"], ["providers", "list"], ["crowdfunding-platforms"], ["advice-providers"],
               ["provider-search", "ltd"])
    for base in listing:
        for bad in ("0", "-1"):
            code, out, err, fetched = run_cli([*base, "--limit", bad, "--json"], LIST_HTML)
            assert code == 2 and not fetched and "Traceback" not in err, (base, bad, code, fetched)
            assert "must be 1 or more" in err
        code, out, _err, _ = run_cli([*base, "--limit", "1", "--json"], LIST_HTML)
        assert code == 0, (base, code)
    code, out, _err, _ = run_cli(["warnings", "list", "--limit", "2", "--json"], LIST_HTML)
    assert [r["id"] for r in json.loads(out)["records"]] == ["item-3", "item-2"]
    print("[PASS] list commands reject --limit below 1 before fetching")

    download = ["warnings", "download", "--date-from", "2025-05-01", "--date-to", "2025-05-31"]
    for bad in ("0", "-1"):
        code, out, err, fetched = run_cli([*download, "--limit", bad, "--json"], CSV_BODY)
        assert code == 2 and not fetched and "Traceback" not in err, (bad, code, fetched)
        assert "must be 1 or more" in err
    for limit, want in (("1", 1), ("2", 2)):
        code, out, _err, _ = run_cli([*download, "--limit", limit, "--json"], CSV_BODY)
        meta = json.loads(out)["meta"]
        assert code == 0 and (meta["total_rows"], meta["returned"]) == (3, want), (limit, meta)
    print("[PASS] warnings download rejects --limit below 1 before fetching")

if __name__ == "__main__":
    limit_checks()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
