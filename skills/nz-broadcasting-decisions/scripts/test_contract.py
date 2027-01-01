#!/usr/bin/env python3
"""Verify BSA paging and decision fields without network access."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
DETAIL = (FIX / "detail.html").read_text(encoding="utf-8")
CARD = (FIX / "summary.html").read_text(encoding="utf-8")
SLUG = "peace-movement-aotearoa-and-radio-new-zealand-ltd-2026-025-26-august-2026"
PAGE = f"""<link rel="canonical" href="{cli.ARCHIVE}">
{CARD}
<a class="pagination__prev visible" href="{cli.PATH}?start=0">Previous</a>
<a href="{cli.PATH}?start=0" class="p--large pagination__link">1</a>
<span aria-current="page">2</span>
<a class="pagination__next " href="">Next</a></html>"""


def invoke(code, response, *args):
    with patch.object(cli, "fetch_text") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = response
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, PAGE, "list", "--page", "2")
    wrong = PAGE.replace('?start=0" class=', '?start=10" class=')
    invoke(6, wrong, "list", "--page", "2")
    row, = data["results"]
    assert row["slug"] == SLUG and "Declined to determine" in row["summary"]
    assert data["meta"]["paging_complete"] and data["meta"]["next_page"] is None
    detail, = invoke(0, DETAIL, "show", SLUG)["results"]
    assert detail["number"] == "2026-025" and detail["decision_date"] == "2026-08-26"
    assert detail["standards"] == ["Codebook 2022: Balance", "Codebook 2022: Accuracy"]
    assert detail["standards_breached"] is None
    extra = "<h5>Standards Breached</h5><ul><li><a>Example</a></li></ul>"
    changed = DETAIL.replace("</ul> </div> </div>", "</ul>" + extra + "</div> </div>")
    assert invoke(0, changed, "show", SLUG)["results"][0]["standards_breached"] == ["Example"]

    with patch.object(cli, "fetch_text", return_value=changed), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["show", SLUG]) == 0
    assert "Standards breached | Example" in out.getvalue()


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    historical = PAGE.replace("00:00:00", "13:00:00")
    assert invoke(0, historical, "list", "--page", "2")["meta"]["latest_data"] == "2026-08-26"
    assert invoke(0, DETAIL.replace("00:00:00", "23:59:59"), "show", SLUG)["results"][0]["decision_date"] == "2026-08-26"
    mixed = historical.replace(CARD.replace("00:00:00", "13:00:00"),
                               CARD.replace("00:00:00", "26:00:00") + CARD.replace(SLUG, "other"))
    partial = invoke(0, mixed, "list", "--page", "2")
    assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["skipped"][0]["position"] == 1
    assert partial["results"][0]["slug"] == "other"
    for stamp in ("24:01:00", "12:64:00", "13:00", "13:00:60"):
        invoke(6, PAGE.replace("00:00:00", stamp), "list", "--page", "2")
    out_of_range = (FIX / "past-end.html").read_text()
    invoke(2, out_of_range, "list", "--page", "1000")
    invoke(6, out_of_range.replace("4550", "44"), "list", "--page", "1000")
    invoke(6, out_of_range.replace("9980", "0"), "list", "--page", "1000")
    invoke(6, out_of_range.replace("9980", "0"), "list", "--page", "2")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "", cli.ARCHIVE + "?start=0")):
        assert cli.fetch_text(cli.ARCHIVE) == PAGE
    for final, status in ((cli.ARCHIVE.rstrip("/") + "?start=10", 0), (cli.ARCHIVE, 6),
                          (cli.ARCHIVE + "?start=0", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "", final)):
            assert cli.lookup(["list", "--page", "2"]).get("error", {}).get("code", 0) == status
    invoke(2, PAGE, "list", "--page", "0")
    invoke(2, DETAIL, "show", "../invalid")
    invoke(6, DETAIL, "show", "other")
    invoke(6, PAGE, "list")
    for bad in ("", PAGE[:-10], PAGE.replace(CARD, ""), PAGE.replace(CARD, CARD * 2),
                PAGE.replace("2026", "2099"), PAGE.replace("start=0", "start=10"),
                PAGE.replace("wysiwyg-content", "other"), PAGE.replace("August", "May")):
        invoke(6, bad, "list", "--page", "2")
    for field in ("Broadcaster", "Number", "datetime", "decision-details"):
        invoke(6, DETAIL.replace(field, "unknown"), "show", SLUG)
    invoke(4, cli.nzfetch.Blocked("403"), "list")
    invoke(5, cli.nzfetch.FetchError("unavailable"), "list")
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    invoke(2, missing, "show", "unknown-decision")
    invoke(5, missing, "list")
    missing.asked_to_wait = True
    invoke(5, missing, "show", "unknown-decision")
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), "list")
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] BSA dates, paging, standards, failures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
