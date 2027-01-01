#!/usr/bin/env python3
"""Test period alignment, region filtering, provisional counts and failures offline."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixtures, YTD, HOLIDAY
from contract_test import audit_skill

REGION = ["ytd", "--region", "Auckland"]
HOL = ["holidays"]


def run(code, source=YTD, args=REGION, local=False):
    output = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
            patch.object(cli, "fetch_text", side_effect=[source]) as fetch:
        clock.now.return_value = datetime(2026, 12, 24, 8, tzinfo=timezone.utc)
        assert cli.main([*args, "--json"]) == code
        assert fetch.call_count == int(not local)
    data = json.loads(output.getvalue())
    meta = data["meta"]
    assert meta["source_url"] in (cli.DAILY, cli.HOLIDAY) and meta["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert meta["total"] == len(data["results"]) and meta["paging_complete"]
        assert meta["latest_data"].endswith("+13:00") and "Provisional" in meta["warning"]
    return data


def detail_page(group):
    title = "Regions" if group == "region" else group.title()
    name = {"region": "Manawatū/Whanganui", "role": "Driver", "gender": "Female"}[group]
    christmas = "Christmas - New Year" if group == "region" else "Christmas"
    tabs = [(christmas, 9, 0), ("Easter", 2, 1), ("Labour", 4, 5), ("Matariki", 3, 1),
            ("Sovereign’s Birthday", 6, 3)]
    block = f'<h4 class="tabset">{title}</h4>'
    for tab, previous, current in tabs:
        years = ("2025/2026", "2026/2027") if tab == christmas else ("2025", "2026")
        block += (f'<h5>{tab}</h5><table class="table"><tr><th>{group}</th>'
                  f'<th>{years[0]}</th><th>{years[1]}</th></tr>'
                  f'<tr><td>{name}</td><td>{previous}</td><td>{current}</td></tr></table>')
    return HOLIDAY.replace("</html>", block + "</html>")


def check_details():
    for group in ("region", "role", "gender"):
        args = ["holidays", "--by", group]
        page = detail_page(group)
        rows = run(0, page, args)["results"]
        assert len(rows) == 5 and rows[0]["marked_period_to_date"] == ["2026/2027"]
        assert group.title() in rows[0]["labels"] and rows[2]["holiday"] == "Labour Weekend"
        assert rows[2]["deaths"]["2026"] == 5
        run(6, page.replace("<td>9</td><td>0", "<td>8</td><td>0"), args)
        run(6, page.replace("<h5>Easter", "<h5>Unknown"), args)
    page = detail_page("gender").replace("<th>2025/2026</th>", "<th>2024/2025</th><th>2025/2026</th>", 2)
    page = page.replace("<th>2024/2025</th>", "", 1).replace("<td>Female</td><td>9", "<td>Female</td><td>8</td><td>9")
    assert run(0, page, ["holidays", "--by", "gender"])["results"][0]["deaths"]["2024/2025"] == 8
    run(6, page.replace("2024/2025", "2014/2015"), ["holidays", "--by", "gender"])
    # The published Labour detail omits an all-zero year in the national summary.
    summary, detail = detail_page("role").split('<h4 class="tabset">')
    summary = summary.replace("<th>trend</th><th>2025</th>", "<th>trend</th><th>2024</th><th>2025</th>")
    summary = summary.replace("<td></td>", "<td></td><td>0</td>")
    missing = summary + '<h4 class="tabset">' + detail
    rows = run(0, missing, ["holidays", "--by", "role"])["results"]
    assert "2024" not in rows[2]["deaths"]
    run(6, missing.replace("<td>0</td>", "<td>1</td>"), ["holidays", "--by", "role"])
    with (patch.object(cli, "datetime", wraps=datetime) as clock,
          patch.object(cli, "fetch_text", return_value=missing), redirect_stdout(io.StringIO()) as out):
        clock.now.return_value = datetime(2026, 12, 24, 8, tzinfo=timezone.utc)
        assert cli.main(["holidays", "--by", "role"]) == 0
    assert "Labour Weekend, Role Driver" in out.getvalue()
    region = "Manawatu–Whanganui"
    assert run(0, args=["ytd", "--region", region])["meta"]["totals"]["2026"] == 2
    doc = run(0, detail_page("region"), ["holidays", "--region", region])
    assert doc["meta"]["region"] == "Manawatū/Whanganui"
    run(2, detail_page("region"), ["holidays", "--region", "Test"])
    changed = YTD.replace("1,3,2,6", "1,3,null,4")
    doc = run(0, changed)
    assert doc["meta"]["skipped_count"] == 1 and "Manawatū" in doc["meta"]["skipped"][0]
    run(6, changed, ["ytd", "--region", region])
    doc = run(0, YTD.replace("1,3,2,6", "1,null,2,6"))
    assert doc["meta"]["partial"] and doc["meta"]["totals"]["2026"] == 1
    assert "December" in doc["meta"]["warning"] and len(doc["results"]) == 1
    for old, new, name in (("<td>6</td>", "", "Sovereign"), ("<td>9", "<td>-", "Christmas")):
        doc = run(0, HOLIDAY.replace(old, new), HOL)
        assert len(doc["results"]) == 4 and doc["meta"]["skipped_count"] == 1
        assert name in doc["meta"]["warning"]
    page = detail_page("role").replace("<td>Driver</td><td>9", "<td>Driver</td><td>?")
    doc = run(0, page, ["holidays", "--by", "role"])
    assert "Driver" in doc["meta"]["skipped"][0] and len(doc["results"]) == 4
    # One unreadable period must not hide a contradiction in another column.
    page = detail_page("role").replace("<td>Driver</td><td>9</td><td>0",
                                       "<td>Driver</td><td>8</td><td>0</td></tr>"
                                       "<tr><td>Passenger</td><td>1</td><td>?")
    args = ["holidays", "--by", "role"]
    assert run(0, page, args)["meta"]["skipped_count"] == 1
    for wrong in ("0", "2"):
        run(6, page.replace("<td>Passenger</td><td>1", f"<td>Passenger</td><td>{wrong}"), args)


def check():
    fixtures()
    assert run(0, args=["ytd", "--by", "role"])["results"][1]["deaths"]["2026"] == 0
    assert run(0, args=["ytd", "--region", "manawatu/Whanganui"])["meta"]["totals"]["2026"] == 2
    assert run(0, HOLIDAY, HOL)["results"][0]["marked_period_to_date"] == ["2026/2027"]
    current = HOLIDAY.replace("2025/2026", "2025-2026").replace("2026/2027", "2026-2027")
    assert run(0, current, HOL)["results"][0]["marked_period_to_date"] == ["2026-2027"]
    run(6, current.replace("2026-2027", "2026-2028"), HOL)
    for target, code in ((cli.HOLIDAY + "/", 0), (cli.DAILY, 6)):
        with (patch.object(cli.nzfetch, "fetch_bytes", return_value=(current.encode(), "text/html", target)),
              patch.object(cli, "datetime", wraps=datetime) as clock):
            clock.now.return_value = datetime(2026, 12, 24, 8, tzinfo=timezone.utc)
            assert cli.read(HOL).get("error", {}).get("code", 0) == code
    assert run(0, HOLIDAY.replace("red !", "black !"), HOL)["results"][0]["marked_period_to_date"] == []
    for args in ([], ["ytd", "--region", " "], ["ytd", "--by", "driver"], ["holidays", "--region", "Otago", "--by", "gender"],
                 ["holidays", "--by", "age"], ["ytd", "--by", "region"]):
        run(2, args=args, local=True)
    for region in ("Missing", "Total", "Auck"):
        run(2, args=["ytd", "--region", region])
    for page, args in [(YTD, REGION), (HOLIDAY, HOL)]:
        for bad in ("", page[:-12], page.replace("</html>", "<link rel='alternate next'></html>"), page + '<a rel="next">Next</a>'):
            run(6, bad, args)
    for old, new in [("Updated on 24", "Updated on 20"), ("01:02 AM", "11:59 PM"),
                     ("24 Dec for each", "23 Dec for each"), ("Deaths - year to date", "Fatal crashes"),
                     ('data-for="htmlwidget-month"', 'data-for="missing"'), ("Crash month</th>", "Month</th>"),
                     ("1,3,2,6", "1,3,2,7"), ("1,3,2,6", "1,3,6"),
                     ("1,3,2,6", "1,3,-1,3"), ("2025</th>", "2024</th>"), ("April", "December")]:
        assert old in YTD
        run(6, YTD.replace(old, new))
    assert "over 36 hours" in run(0, HOLIDAY.replace("12-24", "12-20"), HOL)["meta"]["warning"]
    for old, new in [("2026/2027", "2026/2028"), ("Matariki", "Other"),
                     ("red !", "green !")]:
        assert old in HOLIDAY
        run(6, HOLIDAY.replace(old, new), HOL)
    run(4, cli.nzfetch.Blocked("403"))
    run(5, cli.nzfetch.FetchError("timeout"))
    assert run(4, cli.nzfetch.RateLimited("429", retry_after="60"))["error"]["retry_after"] == "60"


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

if __name__ == "__main__":
    check_details()
    check()
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
