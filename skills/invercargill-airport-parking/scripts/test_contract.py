#!/usr/bin/env python3
"""Test parking tariff rows, dates and unavailable sources offline."""
import json
import re
from unittest.mock import patch
import cli
from smoke_test import GUIDE, RATES, NOW, ROOT, check
from contract_test import audit_skill


def query(*args, rates=RATES, guide=GUIDE, now=NOW, code=0):
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[guide, rates]):
        clock.now.return_value = now
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["publisher"] == cli.OWNER
    if code:
        assert data["results"] == []
    return data


def cases():
    check()
    data = query()
    assert data["meta"]["latest_data"] == "2026-07-01" and data["meta"]["paging_complete"]
    assert data["results"][0]["amount"] == "FREE"
    query("--duration", "seven", code=2)
    query("--page", "2", code=2)
    assert "Stale" in query(now=NOW.replace(year=2027, month=7, day=1))["meta"]["note"]
    assert "Stale" in query(guide=GUIDE.replace("2026-08", "2024-08"))["meta"]["note"]
    for old, new in (("2026/2027", "2024/2025"), ("2026-08", "2030-08"),
                     ("</html>", ""), ("</html>", "<a rel='next'></a></html>"),
                     ("Casual Tariff", "Contract"), ("do not honour", "honour")):
        query(rates=RATES.replace(old, new), code=6)
    for old in ("10 minutes", "No Cash payments", "2026-08-28", "Parking Terms and Conditions"):
        query(guide=GUIDE.replace(old, ""), code=6)
    row = re.findall("<tr>.*?</tr>", RATES)[1]
    for replacement in ("", row + row, row.replace("6.50", "6.5"), row.replace("6.50", "7.20"),
                        row.replace("6.50", "<del>6.50</del>"), row.replace("<tr>", "<tr hidden>"),
                        row.replace("30-45", "30-35"), "<!--" + row + "-->"):
        d = query(rates=RATES.replace(row, replacement))
        assert d["meta"]["partial"] and d["meta"]["returned"] == 7
        assert all(r["tariff_label"] != "30-45" for r in d["results"])
    d = query(guide=GUIDE.replace("$17.00", "$19.00"))
    assert d["meta"]["partial"] and d["meta"]["skipped"] == ["Additional day (guideline price differs)"]
    for hidden in ('<del>$17.00</del>', '<span hidden>$17.00</span>'):
        d = query(guide=GUIDE.replace("$17.00", hidden))
        assert d["meta"]["partial"] and d["meta"]["returned"] == 7
        assert d["meta"]["skipped"] == ["Additional day (cannot match guideline)"]
        assert d["results"][-1]["amount"] == "$134.00"
    query(guide=GUIDE.replace("<div data-widget", "<div hidden data-widget"), code=6)
    query(guide=GUIDE.replace("10 minutes", "<s>10 minutes</s>"), code=6)
    rule = "<strong>You must exit the carpark within 10 minutes of paying.</strong>"
    assert rule in GUIDE
    nested = GUIDE.replace(rule, "<p>" + rule + "</p>")
    assert not query(guide=nested)["meta"]["partial"]
    query(guide=nested.replace("10 minutes", "<del>10 minutes</del>"), code=6)
    query(guide="", code=6)
    query(rates=cli.nzfetch.Blocked("403"), code=4)
    query(guide=cli.nzfetch.FetchError("timeout"), code=5)
    limited = query(guide=cli.nzfetch.RateLimited("429", retry_after="20"), code=4)
    assert limited["error"]["retry_after"] == "20"


if __name__ == "__main__":
    from cli import NZ, datetime
    assert datetime(2027, 1, 1, tzinfo=NZ).tzname() == "NZDT"
    assert datetime(2026, 7, 1, tzinfo=NZ).tzname() == "NZST"
    cases()
    result = audit_skill(ROOT)
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
