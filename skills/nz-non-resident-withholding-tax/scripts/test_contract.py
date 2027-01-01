#!/usr/bin/env python3
"""Check the NRWT schedules without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/nrwt.html").read_text(encoding="utf-8")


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
    assert invoke(final="https://www.ird.govt.nz" + cli.CANONICAL_PATH)["results"] == data["results"]
    invoke(final=cli.SOURCE_URL.replace("https:", "http:"), expected=6)
    invoke(final=cli.SOURCE_URL.rsplit("/", 1)[0] + "/", expected=6)
    meta = data["meta"]
    assert meta["latest_data"] == "2026-09-07" and meta["timezone"] == "Pacific/Auckland"
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 41
    assert "Fiji and Malaysia" in meta["rate_key"]["associated persons"]
    assert meta["additional_rates"]["dividends"] == "30%"
    assert len(meta["additional_rates"]["conditions"]) == 3
    aus = invoke("--place", "australia")
    assert aus["results"][0]["dividends"] == "0, 5 or 15% f"
    assert "additional_rates" not in aus["meta"] and aus["meta"]["returned"] == 1
    assert invoke("--place", "Türkiye")["results"][0]["associated_interest"] == "10% or 15% max"
    assert invoke("--place", "Malaysia")["results"][0]["interest"] == "15% f"
    for alias, place in (("“Sōuth–Korea”", "Korea, Republic of (South Korea)"),
                         ("Republic of Korea", "Korea, Republic of (South Korea)"),
                         ("U.S.A.", "United States of America"), ("US", "United States of America"),
                         ("United States", "United States of America"), ("UK", "United Kingdom"),
                         ("Turkey", "Türkiye"), ("Vietnam", "Viet Nam"), ("UAE", "United Arab Emirates"),
                         ("Slovakia", "Slovak Republic"), ("Czechia", "Czech Republic"),
                         ("Russia", "Russian Federation")):
        assert invoke("--place", alias)["results"][0]["place"] == place
    for bad in (PAGE.replace("10% f", "?", 1), PAGE.replace("<td>10% f</td>", "", 1)):
        partial = invoke(page=bad)
        assert partial["meta"]["skipped_count"] == 1 and not partial["meta"]["paging_complete"]
        assert "Australia" in partial["meta"]["skipped_rows"][0] and len(partial["results"]) == 40
        assert "Australia" in invoke("--place", "UK", page=bad)["meta"]["notice"]
        invoke("--place", "Australia", page=bad, expected=6)
    duplicate = invoke(page=PAGE.replace("Australia", "Austria"))
    assert duplicate["meta"]["skipped_count"] == 2 and len(duplicate["results"]) == 39
    for label in ("?", "N/A", "Unknown"):
        damaged = PAGE.replace("Australia", label)
        assert invoke(page=damaged)["meta"]["skipped_count"] == 1
        invoke("--place", label, page=damaged, expected=6)
    renamed = PAGE.replace("United Kingdom", "U.K.")
    assert invoke("--place", "U.K.", page=renamed)["results"][0]["place"] == "U.K."
    clash = PAGE.replace("Australia", "UK")
    assert invoke(page=clash)["meta"]["skipped_count"] == 2
    invoke("--place", "UK", page=clash, expected=6)
    invoke(page=PAGE + '<a href="/2" rel="nofollow next">More</a>', expected=6)
    invoke(page=PAGE + "<p>Service&nbsp;unavailable</p>", expected=6)
    assert "alias" in invoke("--place", "United", expected=2)["error"]["message"]
    invoke("--place", "", expected=2)
    invoke("--page", "2", expected=2)
    assert "over 365" in invoke(page=PAGE.replace("2026", "2024"))["meta"]["notice"]
    for page in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("2026", "2027"),
                 PAGE.replace(">Interest<", ">Rate<"), PAGE.replace("10% f", "10 f"), PAGE.replace("Fiji and", ""),
                 PAGE.replace("10% max", "10% f"),
                 PAGE.replace("</table>", ""), PAGE.replace("<li>", "<p>"), PAGE.replace("30%", ""),
                 PAGE.replace("</tbody>", "<tr></tr></tbody>"), PAGE + '<a rel="next">Next</a>'):
        invoke(page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
