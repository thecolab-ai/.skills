#!/usr/bin/env python3
"""Offline tests using trimmed page structure with synthetic content."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
GUIDE = (ROOT / "tests/fixtures/guidance.html").read_text(encoding="utf-8")
DISCLAIMER = (ROOT / "tests/fixtures/disclaimer.html").read_text(encoding="utf-8")


def check(expected, guide=GUIDE, terms=DISCLAIMER, topic="pet"):
    pages = iter((guide, terms))

    def fetch(url, **kwargs):
        body = next(pages)
        if isinstance(body, Exception):
            raise body
        return body.encode(), "text/html", url

    stream = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", fetch), patch.object(cli.time, "sleep") as pause, redirect_stdout(stream):
        code = cli.main([topic, "--json"])
    out = json.loads(stream.getvalue())
    assert code == expected, out
    assert out["meta"]["source_url"].startswith(cli.SITE)
    assert out["meta"]["publisher"] == cli.OWNER and out["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert out["results"] == [] and out["error"]["code"] == expected
        return out["error"]
    pause.assert_called_once_with(5)
    return out


def check_fixtures():
    out = check(0)
    meta = out["meta"]
    rows = out["results"]
    assert meta["latest_data"] == "2026-06-29" and meta["total"] == len(rows) == 6
    assert "Text with emphasis & a link." in rows[1]["text"]
    assert "• Condition one\n• Condition two" in rows[1]["text"] and rows[1]["links"] == [cli.HOME]
    assert rows[-1]["text"] == "Example five\nLast condition."
    terms = meta["general_disclaimer"]
    assert terms["meta"]["latest_data"] == "2023-04-27"
    assert terms["results"][-1]["text"] == "Example terms.\nSecond line."
    check(2, topic="unknown")
    check(6, GUIDE.replace("Charging a pet bond", "Charging a general bond"))
    check(6, GUIDE.replace("6705-", "9999-"))
    check(6, GUIDE.replace("content-lastupdated", "changed"))
    check(6, GUIDE.replace("June 2026", "June 2999"))
    check(6, GUIDE.replace("June 2026", "June 2025"))
    check(6, GUIDE.replace("</li>", ""))
    check(6, GUIDE.replace("</html>", '<a rel="next"></a></html>'))
    check(6, GUIDE.replace("</html>", "<a class='next' href='/bond/2'>2</a></html>"))
    check(6, GUIDE.replace("6709-once-a-landlord-charges-a-pet-bond", "6707-how-much-landlords-can-charge-for-pet-bond"))
    check(6, GUIDE.replace("</html>", ""))
    check(6, "")
    check(6, terms=DISCLAIMER.replace("elementaccordion", "changed"))
    check(4, cli.nzfetch.Blocked("blocked"))
    check(5, terms=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(4, terms=limited)["retry_after"] == "120"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("guidance, pet bond sections, disclaimer and failures")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
