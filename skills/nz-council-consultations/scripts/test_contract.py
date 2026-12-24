#!/usr/bin/env python3
"""Exercise consultation cards, incomplete paging and explicit no-result text."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import re
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
PAGE, EMPTY, QUICK = [(FIX / name).read_text(encoding="utf-8")
                      for name in ("consultation.html", "notice.html", "quick.html")]


def run(key="whangarei", source=PAGE, closed=False, code=0):
    output = io.StringIO()
    args = [key, "--json"]
    if closed:
        args.append("--closed")
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]) as fetch, redirect_stdout(output):
        assert cli.main(args) == code
    data = json.loads(output.getvalue())
    assert fetch.call_count == int(key in cli.SITES)
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["returned"] == sum("title" in row for row in data["results"])
    return data


def checks():
    current = run()
    assert current["meta"]["total"] == 1 and current["results"][0]["closing_text"].startswith("Survey")
    card, = re.findall(r'<div class="list-item-container.*?</div>', PAGE, re.S)
    closed = PAGE.replace(card, "".join(card.replace("/Example", f"/Example{i}") for i in range(10)))
    closed = (closed.replace("Current consultations", "Closed consultations").replace("1 Result", "15 Result")
              .replace("Page 1 of 1", "Page 1 of 2").replace("closing small", "closing date-expired small"))
    data = run(source=closed, closed=True)
    assert data["meta"]["partial"] and not data["meta"]["paging_complete"]
    assert data["meta"]["total"] == 15 and len(data["results"]) == 10
    q = run("horowhenua", QUICK)
    assert q["meta"]["partial"] and q["meta"]["total"] is None
    assert q["results"][0]["closing_text"] is None and "2026" in q["results"][0]["summary"]
    notice = run("palmerston-north", EMPTY)
    assert notice["results"][0]["notice"] == cli.EMPTY and notice["meta"]["total"] == 0
    run("missing", code=2)
    run("horowhenua", QUICK.replace("</html>", "Next page</html>"), code=6)
    for bad in ("", PAGE[:-11], PAGE.replace("1 Result", "2 Result"), PAGE.replace("list-item-title", "removed"),
                PAGE.replace("Page 1 of 1", "Page 2 of 2"), PAGE.replace("www.wdc", "wrong"),
                PAGE.replace("submission-closing", "unrecognised")):
        run(source=bad, code=6)
    run(source=cli.nzfetch.Blocked("403"), code=4)
    run(source=cli.nzfetch.FetchError("timeout"), code=5)
    assert run(source=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)["error"]["retry_after"] == "30"


if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
