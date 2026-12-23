#!/usr/bin/env python3
"""Offline award sections, search and error checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    source = (ROOT / "tests/fixtures/results.html").read_text(encoding="utf-8")
    medals = source[source.index('<img data-src="Awards_Logo_2026_Gold'):source.index("</article>")]
    sample = source.replace(medals, medals + medals.replace("Gold", "SILVER") + medals.replace("Gold", "Bronze"))
    counts = dict(champion=1, category=1, special=1, gold=2, silver=2, bronze=2)

    def run(args, code=0, reply=sample):
        output = io.StringIO()
        with patch.object(cli, "COUNTS", counts), redirect_stdout(output), \
                patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]):
            actual = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["publisher"]
        assert data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert data["meta"]["total"] == len(data["results"])
        assert data["meta"]["listing_count"] == 9 and data["meta"]["paging_complete"]
        assert data["meta"]["latest_data"] == "2026-03-19"
        return data["results"]

    assert len(run([])) == 9
    trophy, = run(["--award", "champion"])
    assert trophy["sponsor"] == "Alpha" and trophy["winner"] == "Test Dairy, Test Blue"
    bronze, = run(["--search", "kapiti", "--award", "Bronze"])
    assert bronze["winner"] == "Test Dairy, Kāpiti Sample" and bronze["category"] == "Fresh Unripened"
    run(["--search", "Alpha"], 2)
    run(["--award", "Platinum"], 2)
    run(["--search", ""], 2)
    for old, new in (("2026-03", "2025-03"), ("_Gold.png", "_Silver.png"), ("<li>", "<td>"),
                     ("</article>", ""), ("sqs-html-content", "other"), ("<p>Test Dairy", "<p>")):
        run([], 6, sample.replace(old, new, 1))
    run([], 6, "<html></html>")
    run([], 4, cli.nzfetch.Blocked("challenge"))
    run([], 5, cli.nzfetch.FetchError("timeout"))
    assert run([], 4, cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))["retry_after"] == "30"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("awards")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
