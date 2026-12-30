#!/usr/bin/env python3
"""Check filter, fee exceptions, layout failures and upstream errors."""
from contextlib import redirect_stdout
import io
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, fixture


def invoke(code, args=(), page=PAGE):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "fetch_text", side_effect=[page]):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check():
    fixture()
    blank = re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", PAGE, flags=re.S)
    invoke(6, page=blank.replace("Practice</th>", "Name</th>"))
    invoke(6, page="<!--" + blank + "-->")
    empty = invoke(0, page=blank)
    assert empty["results"] == [] and "No fees listed" in empty["meta"]["notice"]
    invoke(6, page=blank.replace("</html>", "Maintenance</html>"))
    invoke(6, page=PAGE.replace("</tbody>", "<td>$70.00</td></tbody>", 1))
    invoke(6, page=PAGE.replace("</html>", "<a rel='next'>Next</a></html>"))
    partial = re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", PAGE, count=1, flags=re.S)
    urgent = invoke(0, page=partial)
    assert urgent["meta"]["partial"] and "No GP practice fees listed" in urgent["meta"]["notice"]
    assert urgent["results"] == invoke(0, ["--practice", "Urgent"])["results"]
    gp_only = PAGE[:PAGE.rindex("<tbody>")] + "<tbody></tbody>" + PAGE[PAGE.rindex("</tbody>") + 8:]
    gp = invoke(0, ["--practice", "Renwick"], page=gp_only)
    assert gp["meta"]["partial"] and "No urgent fees listed" in gp["meta"]["notice"]
    invoke(6, ["--practice", "Urgent"], page=gp_only)
    invoke(6, page=partial.replace("<tbody></tbody>", "<tbody>Maintenance</tbody>"))
    invoke(6, ["--practice", "Renwick"], page=partial)
    data = invoke(0, ["--practice", "RENWICK"])
    assert data["meta"]["total"] == 3 and data["meta"]["returned"] == 1
    assert data["results"][0]["fees"]["Nurse Consult"] == "N/A"
    assert invoke(0)["results"][0]["fees"]["0–13 Years"] == "Free"
    for args in (["--practice", "missing"], ["--practice", " "], ["--page", "2"]):
        invoke(2, args)
    for old, new in (("</html>", ""), ("18+ Years", "18–64"), ("fee-csc", "other"),
                     ("<tr>", "<tr hidden>"), ("<td", "<th"), ("enrolled", "other")):
        invoke(6, page=PAGE.replace(old, new))
    invoke(6, page=PAGE.replace("</html>", "<a rel='nofollow next' href='?start=25'>Next</a></html>"))
    for old, new in ((">Free</td>", "><del>Free</del></td>"),
                     ('class="fee-free"', 'hidden class="fee-free"'),
                     ("$44.00", "TBC"), ("$44.00", "�"), ('<td class="fee-free">Free</td>', "")):
        bad = PAGE.replace(old, new, 1)
        result = invoke(0, page=bad)
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 3
        assert "Manu Ora" in meta["skipped"][0] and "Manu Ora" in meta["notice"]
        assert [r["practice"] for r in result["results"]] == ["Renwick Medical Centre", cli.URGENT]
        invoke(6, ["--practice", "Manu"], page=bad)
    assert invoke(0, page=PAGE.replace("$36.00", ""))["meta"]["returned"] == 2
    dup = invoke(0, page=PAGE.replace("Renwick Medical Centre", "Manu Ora"))
    assert dup["meta"]["skipped_count"] == 2 and dup["results"][0]["practice"] == cli.URGENT
    damaged_dup = PAGE.replace("Renwick Medical Centre", "Mānu Ora").replace("$36.00", "TBC")
    assert invoke(0, page=damaged_dup)["meta"]["skipped_count"] == 2
    invoke(6, ["--practice", "Manu"], page=damaged_dup)
    invoke(6, ["--practice", "Manu"], page=PAGE.replace("$44.00", "$44.001"))
    for separator in ("", "&nbsp;"):
        compact = PAGE.replace("$54.00 (", "$54.00" + separator + "(")
        fees = invoke(0, ["--practice", "Renwick"], page=compact)["results"][0]["fees"]
        assert "(18–64)" in fees["18+ Years"]
    urgent_bad = invoke(0, page=PAGE.replace("$75.00", "unknown"))
    assert "urgent fees verified" in urgent_bad["meta"]["notice"] and urgent_bad["meta"]["returned"] == 2
    assert invoke(0, page=PAGE.replace("0–13 Years", "0-13 Years"))["results"] == invoke(0)["results"]
    town = invoke(0, ["--location", "‘Blēnheim’"])
    assert [r["practice"] for r in town["results"]] == ["Manu Ora", cli.URGENT]
    assert invoke(0, ["--location", "Howick—Road", "--practice", "Manu"])["meta"]["returned"] == 1
    for args in (["--location", "’"], ["--location", "8am"], ["--practice", "Renwick", "--location", "Blenheim"]):
        invoke(2, args)
    damaged = PAGE.replace("· 219", "219")
    result = invoke(0, ["--location", "Blenheim"], page=damaged)
    assert result["meta"]["skipped_count"] == 1 and result["results"][0]["practice"] == cli.URGENT
    invoke(6, ["--location", "Howick"], page=damaged)
    for bad in (PAGE.replace("· Wairau", "Wairau"), PAGE.replace("· Open", "Open")):
        invoke(6, ["--location", "8am"], page=bad)
        assert invoke(0, ["--location", "Blenheim"], page=bad)["meta"]["skipped_count"] == 1
    invoke(6, ["--practice", "Missing"], page=PAGE.replace("</html>", "Service unavailable</html>"))
    assert invoke(0, page=partial.replace("</html>", "<script>try again</script></html>"))["meta"]["partial"]
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "fetch_text", return_value=damaged):
        assert cli.main(["--location", "Blenheim"]) == 0
    assert "Skipped 1" in out.getvalue() and "Manu Ora" in out.getvalue()
    invoke(6, page="")
    invoke(4, page=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    invoke(5, page=cli.nzfetch.FetchError("timeout"))


def check_redirects():
    url = cli.URL
    equivalent = url + "/"
    body = PAGE
    for final, code in ((equivalent, 0), (url.rsplit("/", 1)[0], 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", final)):
            data = cli.run([])
            assert data.get("error", {}).get("code", 0) == code
            assert bool(data["results"]) == (code == 0)


if __name__ == "__main__":
    check_redirects()
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
