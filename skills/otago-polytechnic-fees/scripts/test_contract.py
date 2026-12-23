#!/usr/bin/env python3
"""Offline lookups, changed headings, withdrawn rows and network failures."""
import json
import re
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, fixtures
from contract_test import audit_skill


def query(*args, page=PAGE, code=0):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data.get("error")
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def check():
    fixtures()
    assert query("--search", "Wanaka")["results"][0]["level"] == "4"
    assert query("--search", "HEALTH")["meta"]["returned"] == 2
    assert query("--search", "Engineering")["meta"]["returned"] == 2
    assert query("--search", "Civil")["results"][0]["scholarship_applied"] == "$19,000"
    for args in [("--search", " "), ("--search", "Dolphins"), ("--page", "2")]:
        query(*args, code=2)
    for page in ("", PAGE[:-12], PAGE.replace("per year", "per point"), PAGE.replace("Scholarship", "Total"),
                 PAGE.replace("tuition only", "includes accommodation"), PAGE.replace(">Health<", "><"),
                 PAGE.replace("online only", ""), PAGE.replace("</tr>", "", 1), PAGE + '<a rel = "next">'):
        query(page=page, code=6)
    for damage in ("&#xfffd;", "\ufffd"):
        data = query(page=PAGE.replace("Snowsport", "Sn" + damage + "wsport", 1))
        assert data["meta"]["partial"] and data["meta"]["returned"] == 4
        assert data["meta"]["total"] == 5 and "Patrol" in data["meta"]["skipped"][0]
        assert data["results"][0]["study_area"] == "Engineering"
        query(page=PAGE.replace("approval", damage), code=6)
    for hidden in ("hidden", 'style="display:none"'):
        query(page=PAGE.replace('<div id="print-area"', f'<div {hidden} id="print-area"', 1), code=6)
        query(page=PAGE.replace("<tbody class=", f"<tbody {hidden} class="), code=6)
    for value in ["", "$21,00", "<s>$21,000</s>", '<span style="display: none">$21,000</span>',
                  "$21,000</td><td>new"]:
        changed = PAGE.replace("$21,000", value, 1)
        data = query(page=changed)
        assert data["meta"]["partial"] and data["meta"]["returned"] == 4
        assert data["meta"]["skipped_count"] == 1 and "Civil" in data["meta"]["skipped"][0]
        query("--search", "Civil", page=changed, code=6)
    civil, = [r for r in re.findall(r"<tr\b.*?</tr>", PAGE, re.S) if "Civil" in r]
    for price, conflict in [("$21,000", False), ("$31,000", True)]:
        other = civil.replace("$21,000", price)
        result = query("--search", "civil", page=PAGE.replace("</tbody>", other + "</tbody>"))
        assert result["meta"]["verified_programme_links"] == 5 and result["meta"]["total"] == 6
        assert len(result["results"]) == 2 and all(r["conflicting_listings"] == conflict for r in result["results"])
    query(page=cli.nzfetch.FetchError("timeout"), code=5)
    query(page=cli.nzfetch.Blocked("403"), code=4)
    limited = query(page=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    check()
    result = audit_skill(ROOT)
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
