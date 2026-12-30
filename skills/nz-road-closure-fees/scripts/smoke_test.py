#!/usr/bin/env python3
"""Offline council schedule checks and one live lookup."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
import re
from pathlib import Path
import unicodedata
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(council, page, code=0, failure=None, redirect=None):
    def reply(url, **kwargs):
        return page.encode(), "text/html", redirect or url.rstrip("/") + "/"
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure or reply):
        clock.now.return_value = datetime(2027, 6, 30, tzinfo=cli.NZ)
        assert cli.main([council, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    for key, count in (("waitaki", 4), ("mackenzie", 5), ("manawatu", 1), ("otorohanga", 10)):
        page = (FIXTURES / (key + ".html")).read_text(encoding="utf-8")
        name = {"manawatu": "Manawatū", "otorohanga": "Ōtorohanga"}.get(key, key)
        invoke(name, page.replace("</html>", '<a href="/more" REL = "nofollow NEXT">More</a></html>'), 6)
        data = invoke(name, page)
        if not name.isascii():
            assert invoke(unicodedata.normalize("NFD", name), page)["results"] == data["results"]
        invoke(name, page, 6, redirect=cli.SOURCES[key][1] + "/archive")
        m, rows = data["meta"], data["results"]
        assert m["paging_complete"] and m["returned"] == m["total"] == len(rows) == count
        assert m["currency"] == "NZD" and m["latest_data"] == "2026/27" and not m["partial"]
        assert "GST" in m["conditions"]
        if key == "waitaki":
            assert rows[2]["fee_nzd"] == "Base Fee + $12.00 / extra road"
            assert invoke(name, page.replace("$12.00", "$13.00"))["results"] == rows[:2] + rows[-1:]
            assert invoke(name, page.replace('rowspan="3"', 'rowspan="1"'))["results"] == rows[::3]
            public, = [r for r in re.findall(r"<tr>.*?</tr>", page, re.S) if "Public events" in r]
            cell = "<td>$123.45</td>"
            withdrawn = public.replace(cell, "<!--<td>$999.00</td>-->")
            partial = invoke(name, page.replace(public, withdrawn))
            assert partial["results"] == rows[:1] + rows[2:] and partial["meta"]["partial"]
            assert partial["meta"]["skipped_count"] == 1 and "Public events" in partial["meta"]["skipped"][0]
            removed = invoke(name, page.replace(public, f"<!--{public}-->"))
            # The activity cell now spans the late fee, displacing its price.
            assert removed["results"] == rows[::2] and removed["meta"]["skipped_count"] == 2
            assert invoke(name, page.replace(public, f"<!--{public}-->" + public))["results"] == rows
            shifted = page.replace("<td>Public", "<td rowspan='2'>Public")
            assert invoke(name, shifted)["results"] == rows[::3]
            assert invoke(name, page.replace('<td class="">&nbsp;</td>', ''))["results"] == rows[:3]
            middle = '<td class="">&nbsp;</td>'
            price = '<td>Base Fee(s) + $123.45</td>'
            swapped = page.replace(middle + "\n" + price, price + "\n" + middle)
            assert swapped != page
            damaged = invoke(name, swapped)
            assert damaged["results"] == rows[:3] and damaged["meta"]["skipped_count"] == 1
        elif key == "mackenzie":
            assert "disbursements" in rows[0]["fee_nzd"] and "traffic management" in rows[2]["charge"]
            assert invoke(name, page.replace(" + disbursements", ""))["results"] == rows[1:]
            invoke(name, page.replace("2026-07-12", "2027-07-01"), 6)
        elif key == "manawatu":
            assert rows[0]["fee_nzd"] == "At cost" and "Notification" in m["conditions"]
        else:
            assert "annually" in rows[0]["conditions"] and rows[0]["fee_nzd"] == "No Charge"
            assert "Unsealed" in rows[-1]["section"] and "Bond" in rows[3]["charge"]
            invoke(name, page.replace("non-commercial", "unknown"), 6)
            invoke(name, page.replace("Sealed Roads", "Unsealed Roads"), 6)
            marker = 'class="feedescription">Application fee for administering the road closure'
            for span in ('" 2"', "'+2'", '"&#32;2"', '2'):
                shifted = invoke(name, page.replace(marker, f"rowspan={span} " + marker))
                assert shifted["results"] == rows[:2] + rows[4:]
                assert shifted["meta"]["skipped_count"] == 2
            for span in (0, 9):
                shifted = invoke(name, page.replace(marker, f"rowspan={span} " + marker))
                assert shifted["results"] == rows[:2] and shifted["meta"]["skipped_count"] == 8
            bond = next(r for r in re.findall(r"<tr>.*?</tr>", page, re.S) if "Plus Bond" in r)
            duplicate = invoke(name, page.replace(bond, bond + bond, 1))
            assert duplicate["meta"]["skipped_count"] == 2 and duplicate["results"] == rows[:3] + rows[4:]
        amount = rows[0]["fee_nzd"]
        for replacement in ("", f"<!--{amount}-->", "TBC", "<s>" + amount + "</s>", amount + "</td><td>$1", "�"):
            bad = page.replace(amount, replacement, 1)
            assert bad != page
            if count == 1:
                invoke(name, bad, 6)
            else:
                partial = invoke(name, bad)
                assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
                assert partial["results"] == rows[1:]
        year = "1 July 2026" if key == "otorohanga" else "2026/27"
        for bad in ("", page[:-12], page + page, page.replace(year, "2025/26"),
                    page.replace(year, "2027/28"), page.replace("<table", "<table hidden"),
                    page + '<a rel="next">'):
            invoke(name, bad, 6)
    invoke("unknown", "", 2)
    invoke("otorohanga", "", 4, cli.nzfetch.Blocked("403"))
    invoke("waitaki", "", 5, cli.nzfetch.FetchError("timeout"))
    limited = invoke("mackenzie", "", 4, cli.nzfetch.RateLimited("429", retry_after="45"))
    assert limited["error"]["retry_after"] == "45"


def main():
    check_fixtures()
    print("[PASS] fixture fees, conditions, partial rows and errors")
    result = cli.lookup(["mackenzie"])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return 0
    assert "error" not in result and not result["meta"]["partial"], result
    assert result["meta"]["total"] == len(result["results"]) and result["results"]
    print("[PASS] live Mackenzie road closure fees", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
