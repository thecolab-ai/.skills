#!/usr/bin/env python3
"""Check both parts, exceptions, dates and exact amounts."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/rates.html").read_text(encoding="utf-8")


def check(code=0, *args, page=PAGE, now=cli.datetime(2026, 12, 1), final=cli.URL, details=False):
    reply = (page.encode(), "text/html", final) if isinstance(page, str) else page
    stream = io.StringIO()
    with patch.object(cli.nztime, "now", return_value=now), patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(stream):
        actual = cli.main([*args, "--json"])
    data = json.loads(stream.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert meta["latest_data"] == "2026-06-11" and meta["effective_from"] == "2026-07-01"
    assert meta["paging_complete"] and meta["listed"] == 104 and meta["total"] == len(data["results"])
    assert "Part 2 applies" in meta["exception_rule"] and "contracted care" in meta["scope"]
    return data if details else data["results"]


def check_fixtures():
    rows = check(now=cli.datetime(2026, 7, 1))
    assert len(rows) == 104 and sum(r["part"] == 2 for r in rows) == 32
    assert check(0, "Far North")[0]["maximum_weekly_nzd_incl_gst"] == "1518.65"
    assert check(0, "101900")[0] == dict(part=2, region="Kaeo", sa2_2023="101900",
                                        maximum_weekly_nzd_incl_gst="1562.61")
    assert len(check(0, "Wanaka", now=cli.datetime(2027, 6, 30))) == 2
    for args in (("absent",), (" ",), ("1019",), ("--page", "2")):
        check(2, *args)
    check(6, now=cli.datetime(2027, 7, 1))
    check(6, now=cli.datetime(2026, 6, 30))
    for old, new in (("GST Inclusive", "GST Exclusive"), ("Part 2 applies", "Part 1 applies"),
                     ("<tr>", ""), ("</html>", ""), ("</td>", ""), ("11 June 2026", "11 June 2099"),
                     ("1 July 2026", "1 July 2025"), ("2026–27", "2025–26"),
                     ("</html>", '<a rel="next"></a></html>')):
        assert old in PAGE
        check(6, page=PAGE.replace(old, new))
    check(6, page="")
    check(6, final=cli.URL + "/maintenance")
    assert check(0, "SA2 101900") == check(0, "SA2: 101900") == check(0, "101900")
    assert check(0, "“SA2 101900”") == check(0, "SA2–101900") == check(0, "101900")
    check(2, "SA2 1019")
    check(2, "101900-")
    check(2, "SA2 101900–")
    corrected = PAGE.replace("Wanganui District", "Whanganui District")
    direct = check(0, "Whanganui", page=corrected, details=True)
    assert direct["results"][0]["region"] == "Whanganui District"
    assert "Spelling match" not in direct["meta"]["note"]
    # A bad price does not resolve a collision between different areas.
    damaged = PAGE.replace("100800", "101900").replace("101900</td><td>$1,562.61", "101900</td><td>pending", 1)
    check(6, "101900", page=damaged)
    assert check(page=damaged, details=True)["meta"]["skipped"] == 2
    damaged = PAGE.replace("Kaitaia West", "Kaeo").replace("100800", "broken")
    check(6, "Kaeo", page=damaged)
    damaged = PAGE.replace("Kaitaia West", "<em>Kaeo</em>")
    check(6, "Kaeo", page=damaged)
    assert all("<em>" not in s for s in check(page=damaged, details=True)["meta"]["skipped_rows"])
    for name, other in [("Milton", "Hamilton City"), ("Palmerston", "Palmerston North City")]:
        result = check(0, name, details=True)
        assert [r["region"] for r in result["results"]] == [name, other]
        assert "Multiple place names" in result["meta"]["note"]
    data = check(0, "Whanganui", details=True)
    assert data["results"] == check(0, "Wanganui District") and "Spelling match" in data["meta"]["note"]
    viewer = check(details=True)["meta"]["boundary_viewer_url"]
    assert viewer.endswith("www.stats.govt.nz/geographic-boundary-viewer/")
    changed = PAGE.replace("www.stats.govt.nz", "example.invalid")
    assert "boundary_viewer_url" not in check(page=changed, details=True)["meta"]
    for old, new, name, count in (("$1,518.65", "$1,518.6", "Far North", 1),
                                  ("100800", "101900", "Kaeo", 2), ("Kaeo", "Milton", "Milton", 2),
                                  ("<td>100800</td>", "", "Kaitaia West", 1)):
        page = PAGE.replace(old, new, 1)
        data = check(page=page, details=True)
        meta = data["meta"]
        assert meta["partial"] and meta["skipped"] == len(meta["skipped_rows"]) == count
        assert name in " ".join(meta["skipped_rows"]) and name in meta["note"]
        assert len(data["results"]) == 104 - count and check(0, "Wanaka", page=page) == check(0, "Wanaka")
        check(6, "Kaeo" if old == "Kaeo" else name, page=page)
    check(4, page=cli.nzfetch.Blocked("challenge"))
    check(5, page=cli.nzfetch.FetchError("unavailable"))
    assert check(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))["retry_after"] == "15"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    report = audit_skill(ROOT)
    if report["ok"]:
        check_fixtures()
        report["checks"].append("dates, rates, exceptions and failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
