#!/usr/bin/env python3
"""Test parking tariff rows, dates and unavailable sources offline."""
import io
import json
import re
from contextlib import redirect_stdout
from unittest.mock import patch
import cli
from smoke_test import GUIDE, RATES, NOW, ROOT, check
from contract_test import audit_skill


def query(*args, rates=RATES, guide=GUIDE, now=NOW, code=0):
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, \
            patch.object(cli, "fetch", side_effect=[guide, rates]):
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
    extra = ("<ul><li>Maximum stay without prior arrangement is 42 days.</li>"
             "<li>Any vehicle parked in the designated mobility spaces needs a pass.</li>"
             "<li>Commercial use of the car park is prohibited.</li>"
             "<li>Vehicles must have a current warrant of fitness.</li>"
             "<li hidden>Maximum stay is 5 days.</li><li>Unrelated term.</li></ul>")
    rules = query(guide=GUIDE.replace("</div>", extra + "</div>"))["meta"]["rules"]
    assert rules == data["meta"]["rules"] + re.findall(r"<li>(.*?)</li>", extra)[:4]
    hidden_terms = GUIDE.replace("</div>", extra.replace("<ul>", "<ul hidden>") + "</div>")
    assert query(guide=hidden_terms)["meta"]["rules"] == data["meta"]["rules"]
    changed = query(rates=RATES.replace("&#8211;", "—").replace("0-30", "0–30"),
                    guide=GUIDE.replace("0-30 minutes", "0–30 minutes").replace("Additional Day", "“Ādditional day”"))
    assert not changed["meta"]["partial"] and changed["results"][0]["duration"] == "0–30 minutes"
    assert changed["results"][3]["tariff_label"] == "1hr — 2hr"
    for bad in ("−30-45", "30 45", "30--45"):
        result = query(rates=RATES.replace("30-45", bad))
        assert result["meta"]["partial"] and result["meta"]["returned"] == 7, bad
    for bad in ("−Additional Day", "Additional Day −:"):
        assert query(guide=GUIDE.replace("Additional Day", bad))["meta"]["returned"] == 7
    for amount in ("-$17.00", "− $17.00"):
        assert query(guide=GUIDE.replace("$17.00", amount))["meta"]["returned"] == 7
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
    with patch.object(cli, "lookup", return_value=d), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped 1 Additional day" in out.getvalue()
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
    query(guide=GUIDE.replace("</html>", '<a REL = "nofollow NeXt" href="/more">2</a></html>'), code=6)
    query(guide="", code=6)
    query(rates=cli.nzfetch.Blocked("403"), code=4)
    query(guide=cli.nzfetch.FetchError("timeout"), code=5)
    limited = query(guide=cli.nzfetch.RateLimited("429", retry_after="20"), code=4)
    assert limited["error"]["retry_after"] == "20"


def check_redirects():
    url, sample = cli.GUIDE, GUIDE
    body = sample.encode()
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", canonical)):
        assert cli.fetch(url) == sample
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", url + "/archive")):
        try:
            cli.fetch(url)
        except ValueError as exc:
            assert "Redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    from cli import NZ, datetime
    assert datetime(2027, 1, 1, tzinfo=NZ).tzname() == "NZDT"
    assert datetime(2026, 7, 1, tzinfo=NZ).tzname() == "NZST"
    cases()
    result = audit_skill(ROOT)
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
