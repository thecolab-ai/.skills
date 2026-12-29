#!/usr/bin/env python3
"""Test rural exceptions and the fee inside a table header offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
PAGE = (FIXTURES / "stations.html").read_text()


def run(*args, expected=0, page=PAGE, failure=None, now=datetime(2026, 12, 24)):
    with patch.object(cli.nztime, "now", return_value=now), \
            patch.object(cli, "fetch_text", return_value=page, side_effect=failure), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    import re
    blank = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", PAGE, count=1, flags=re.S)
    run(page=PAGE.replace('</html>', '<a href="/more" rel = "nofollow next">Next</a></html>'), expected=6)
    run(page=PAGE.replace('</html>', '<a href="?page=2">2</a></html>'), expected=6)
    run(page=blank, expected=6)
    data = run()
    meta = data["meta"]
    assert meta["total"] == meta["returned"] == 2 and meta["latest_data"].endswith("+13:00")
    assert meta["recommended_retail_nzd"] == ["Blue sticker: $3.50", "Pink sticker: $12.50"]
    assert meta["load_schedule"][0] == dict(load="Rubbish bag", limits="up to 5kg", requirement="1 blue sticker")
    assert "or .5 cubic metre" in meta["load_schedule"][1]["limits"]
    assert meta["load_schedule"][1]["requirement"] == "4 blue stickers or 1 pink sticker"
    assert "arrangement" in meta["load_schedule"][-1]["requirement"]
    bay, = run("--station", "tokomaru")["results"]
    assert "trailer" in bay["hours_and_limits"][3] and "Not accepted" in bay["hours_and_limits"][3]
    assert "plus Monday" in bay["hours_and_limits"][-2] and "Boxing Day" in bay["hours_and_limits"][-1]
    river, = run("--station", "WAIAPŪ")["results"]
    assert river["unclear_times"] == ["Saturday 10am -1 2pm"] and river["address"] == "89 Thatcher Rd"
    for args in (("--station", " "), ("--station", "unlisted"), ("--page", "2")):
        run(*args, expected=2)
    assert "old" in run(page=PAGE.replace("2026", "2024", 1))["meta"]["notice"]
    for old, new in (("</html>", ""), ("2026", "2027"), ("1 blue sticker", "blue"),
                     ("$3.50", ""), ("Day and Hours", "Days"), ("Rubbish bag", "Bag"),
                     ("</html>", '<a rel="next">Next</a></html>'), ("</td>", ""), ("<td>", '<td colspan="2">')):
        assert old in PAGE
        run(page=PAGE.replace(old, new, 1), expected=6)
    for bad in ("", "Please sign in", PAGE + PAGE):
        run(page=bad, expected=6)
    broken = PAGE.replace("Not accepted", "")
    m = run(page=broken)["meta"]
    assert m["partial"] and m["skipped"] == ["Tokomaru Bay"] and m["returned"] == 1
    run("--station", "Tokomaru", page=broken, expected=6)
    run(failure=cli.nzfetch.Blocked("403"), expected=4)
    run(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = run(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="40"), expected=4)
    assert limited["error"]["retry_after"] == "40"


def check_earlier_page():
    page = PAGE.split("<h5>Can I use half a sticker")[0] + "</html>"
    data = run("--station", "Waiapū", page=page)
    assert data["results"] == run("--station", "Waiapu")["results"]
    assert data["meta"]["partial"] and len(data["meta"]["missing_conditions"]) == 2
    assert "unknown" in data["meta"]["notice"]
    assert len(data["meta"]["conditions"]) == 4
    run(page=PAGE.replace("</html>", "<h5>Can anyone use a rural transfer station?</h5></html>"), expected=6)


def check_directory_completeness():
    no_place = PAGE.replace("<td><strong>Tokomaru Bay</strong><br />31 Paikea Road </td>", "")
    assert run(page=no_place)["meta"]["skipped"] == ["station row 1"]
    for path in ("/services/transfer-stations?page=2", cli.SOURCE + "?tab=rural&amp;page=2"):
        run(page=PAGE.replace("</html>", f'<a href="{path}">2</a></html>'), expected=6)
    # Two cash answers cannot establish whether the station sells stickers.
    run(page=PAGE.replace("Can I buy stickers", "Can I pay cash"), expected=6)
    missing = PAGE.replace("<td> Tokomaru Bay Four Square </td>", "")
    meta = run("--retailer", "Tokomaru", page=missing, expected=6)["meta"]
    assert meta["skipped"] == ["Tokomaru Bay"] and meta["skipped_count"] == 1
    assert meta["partial"] and meta["returned"] == 0 and meta["total"] == 2


def check_redirects():
    body = PAGE.encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", cli.SOURCE + "/")):
        assert cli.lookup([])["results"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", cli.SOURCE.rstrip("/") + "/other")):
        assert cli.lookup([])["error"]["code"] == 6


def check_outlets_and_rows():
    page = PAGE.replace("Tokomaru Bay Four Square", "John's Shop, Tokomaru Bay Four Square")
    data = run("--retailer", "Jōhn’s–Shop", page=page)
    assert [r["station"] for r in data["results"]] == ["Tokomaru Bay"]
    assert run("--retailer", "four square")["meta"]["returned"] == 2
    assert run("--retailer", "four square", "--station", "Waiapu")["meta"]["returned"] == 1
    run("--retailer", " ’ ", expected=2)
    run("--retailer", "Hikurangi", "--station", "Tokomaru", expected=2)
    assert data["meta"]["conditions"][-2:] == [
        "Can I use half a sticker for half a load? No. Whole stickers only.",
        "Can anyone use a rural transfer station? Yes. Anyone with the correct sticker."]
    run(page=PAGE.replace("Yes. Anyone", "Unknown. Anyone"), expected=6)

    missing = PAGE.replace("<td> Tokomaru Bay Four Square </td>", "")
    meta = run(page=missing)["meta"]
    assert meta["returned"] == 1 and meta["skipped_count"] == 1 and meta["skipped"] == ["Tokomaru Bay"]
    run("--retailer", "Tokomaru", page=missing, expected=6)
    record = PAGE.split("<tbody>")[1].split("</tr>")[0] + "</tr>"
    duplicate = PAGE.replace(record, record + record.replace("Tokomaru Bay", "Tōkomaru–Bay"))
    data = run(page=duplicate)
    assert data["meta"]["skipped"] == ["Tokomaru Bay", "Tōkomaru–Bay"]
    assert [r["station"] for r in data["results"]] == ["Waiapu"]


if __name__ == "__main__":
    check_earlier_page()
    check_directory_completeness()
    check_redirects()
    check_outlets_and_rows()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
