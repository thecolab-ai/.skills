#!/usr/bin/env python3
"""Verify NZQA links and labels offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
F = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = F["grid"] + F["card"] + F["tail"]


def invoke(code, response, *args, standard="91098"):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.side_effect = lambda url, **kw: (response.encode(), "text/html", url)
        result = cli.main([standard, *args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, PAGE, "--year", "2026", "--kind", "exams")
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == 1
    row, = data["results"]
    assert row["url"].endswith("/91098-exm-2026-Opportunity-2.pdf")
    assert row["year"] == 2026 and row["size_label"] == "(1175KB)"
    assert row["label"] == "Examination paper 2026 - Opportunity 2"


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    expired = F["expired"] + F["tail"]
    empty = invoke(2, expired, standard="91027")
    assert "No public assessment resources" in empty["error"]["message"]
    invoke(6, expired, standard="91028")
    invoke(6, expired.replace("expired", "changed"), standard="91027")
    german = F["german"] + F["tail"]
    audio, = invoke(0, german, "--year", "2026", "--kind", "exams", standard="91123")["results"]
    assert audio["url"].endswith("91123-aud-2026.zip") and audio["size_label"] == "(15055KB)"
    invoke(6, german.replace("15055", "15056", 1), standard="91123")
    old = invoke(0, PAGE.replace("2026", "2015"))
    assert old["results"][0]["year"] == 2015 and old["meta"]["latest_data"] is None
    invoke(2, PAGE, "--year", "2011")
    invoke(2, PAGE, "--year", "x")
    invoke(2, PAGE, "--kind", "papers")
    invoke(2, PAGE, "--page", "2")
    invoke(2, PAGE.replace(F["card"], ""))
    assert cli.lookup(["AS91098"])["error"]["code"] == 2
    for bad in ("", PAGE[:-8], PAGE.replace("91098-", "91947-"), PAGE.replace("91098", "91097", 1),
                PAGE.replace("2026/", "2025/"), PAGE.replace("href=", "title="), PAGE+'<a rel="next">',
                PAGE.replace("External Assessment", "Internal"), PAGE.replace(F["card"], F["card"] * 2)):
        invoke(6, bad)
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] filters, integrity, date warning and unavailable responses")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
