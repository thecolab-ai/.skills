#!/usr/bin/env python3
"""Check the RWT schedules without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/rwt.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None, final=cli.SOURCE_URL):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final), side_effect=failure):
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    invoke(page=PAGE.replace("</html>", "Service unavailable</html>"), expected=6)
    invoke(page=PAGE.replace("</html>", '<a href="?view=list&amp;page=2">More</a>' + "</html>"), expected=6)
    assert invoke(final=cli.SOURCE_URL + "/")["results"] == data["results"]
    invoke(final=cli.SOURCE_URL.rsplit("/", 1)[0] + "/", expected=6)
    meta = data["meta"]
    assert meta["latest_data"] == "2026-09-23" and meta["timezone"] == "Pacific/Auckland"
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 3
    others, companies, dividend = data["results"]
    new, old = others["tables"]
    assert new["period"] == "From 31 July 2024" and old["period"] == "Up to 30 July 2024"
    assert new["bands"][1] == dict(taxable_income_nzd="$15,601 to $53,500", rwt="17.5%")
    assert old["bands"][1] == dict(taxable_income_nzd="$14,001 to $48,000", rwt="17.5%")
    assert "45%" in others["conditions"][0] and "33%" in others["conditions"][1]
    assert all(term in companies["conditions"][1] for term in ("28%", "Māori", "testamentary trust"))
    assert "33%" in dividend["conditions"][0] and "may offset" in dividend["conditions"][1]
    joint = meta["joint_accounts"]
    assert "limited partnerships" in joint[0] and joint[1].endswith("one RWT rate.")
    assert "all interest" in joint[2] and "refund" in joint[2] and "Example" not in str(joint)
    assert invoke(page=PAGE.replace("Māori authorities", "‘Maori’–authorities"))["results"][1]
    for bad in (PAGE.replace("<td>17.5%</td>", "<td>?</td>", 1), PAGE.replace("<td>17.5%</td>", "", 1)):
        partial = invoke(page=bad)
        assert partial["meta"]["skipped_count"] == 1 and not partial["meta"]["paging_complete"]
        assert "$15,601" in partial["meta"]["skipped_rows"][0] and "row 2" in partial["meta"]["notice"]
        current, previous = partial["results"][0]["tables"]
        assert current["bands"] == new["bands"][:1] + new["bands"][2:] and previous == old
    gap = invoke(page=PAGE.replace("$15,601", "$15,602"))
    assert gap["meta"]["skipped_count"] == 2 and gap["results"][0]["tables"][0]["bands"] == new["bands"][2:]
    damaged = PAGE.replace("<td>17.5%</td>", "<td>?</td>", 1)
    conflict = invoke(page=damaged.replace("$15,600", "$65,600"))
    assert conflict["results"][0]["tables"][0]["bands"] == new["bands"][3:]
    gap = invoke(page=damaged.replace("$15,601", "$15,602"))
    assert gap["results"][0]["tables"][0]["bands"] == new["bands"][2:]
    invoke(page=PAGE + '<a href="/2" rel="nofollow next">More</a>', expected=6)
    invoke(page=PAGE + "<p>Service&nbsp;unavailable</p>", expected=6)
    invoke("--income", "15000", expected=2)
    invoke("--page", "2", expected=2)
    older = invoke(page=PAGE.replace("2026", "2024"))
    assert older["results"] == data["results"] and "2024-09-23" in older["meta"]["notice"]
    upcoming = invoke(page=PAGE.replace("July 2024", "July 2027"))
    assert "2027-07-31" in upcoming["meta"]["notice"] and "upcoming" in upcoming["meta"]["notice"]
    for page in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("2026", "2027"),
                 PAGE.replace("Your total taxable income", "Net income"), PAGE.replace("may offset", "offset"),
                 PAGE.replace("</table>", ""), PAGE.replace("45%", "%"),
                 PAGE.replace("30 July", "29 July"), PAGE.replace("17.5%", "17.5"), PAGE.replace("28%", ""),
                 PAGE.replace("</tbody>", "<tr></tr></tbody>"), PAGE + '<a rel="next">Next</a>'):
        invoke(page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
