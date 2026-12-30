#!/usr/bin/env python3
"""Check Simplicity returns without network access."""
import io
import json
from datetime import datetime
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


class Fixed(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2024, 4, 2, tzinfo=tz)


PAGE = (ROOT / "tests/fixtures/investment.html").read_text(encoding="utf-8")
KIWI = (ROOT / "tests/fixtures/kiwisaver.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None, final=None):
    out = io.StringIO()
    reply = (page.encode(), "text/html", final or cli.SOURCES.get(args[0]))
    with redirect_stdout(out), patch.object(cli, "datetime", Fixed), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=failure):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] in cli.SOURCES.values() and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    invoke("investment", expected=6, final=cli.SOURCES["kiwisaver"])
    data = invoke("investment", final=cli.SOURCES["investment"] + "/")
    meta = data["meta"]
    assert meta["latest_data"] == "2024-03-31" and meta["partial"] and meta["paging_complete"]
    assert meta["total"] == meta["returned"] == 11
    growth = invoke("investment", "--fund", "growth")["results"]
    assert len(growth) == 2 and growth[0]["return_percent"]["5 years annualised"] is None
    assert growth[1]["return_percent"]["1 Month"] == -2.01
    homes, = invoke("investment", "--fund", "“Hōmes & Income”")["results"]
    assert homes["name"] == "Homes and Income Fund" and homes["category"] == "Diversified and Thematic"
    hedged, = invoke("investment", "--fund", "Hedged–Global Share")["results"]
    assert hedged["category"] == "Single Sector" and hedged["name"] == "Hedged Global Share Fund"
    assert len(invoke("investment", "--fund", "hedged")["results"]) == 2
    assert len(invoke("investment", "--fund", "global share")["results"]) == 2
    invoke("investment", page=PAGE.replace("Single Sector", "Other"), expected=6)
    legacy = PAGE.replace("<h4>Diversified and Thematic</h4>", "").replace("<h4>Single Sector</h4>", "")
    old = invoke("investment", page=legacy)
    assert old["results"] == [{k: v for k, v in row.items() if k != "category"} for row in data["results"]]
    assert "categories unavailable" in old["meta"]["basis"]
    for odd in (PAGE.replace("-2.01%", "3", 1), PAGE.replace("<td>-1.02%</td>", "", 1),
                PAGE.replace("-2.01%", '<svg class="svg-down"></svg>2.01%', 1)):
        partial = invoke("investment", page=odd)
        meta = partial["meta"]
        assert meta["partial"] and meta["returned"] == 10 and meta["catalogue_total"] == 11
        assert meta["skipped_count"] == 1 and meta["skipped"][0] in meta["basis"]
        assert meta["skipped"][0] not in [r["name"] for r in partial["results"]]
    two = PAGE.replace("-2.01%", "3")
    assert invoke("investment", page=two)["meta"]["skipped"] == ["Growth Fund", "NZ Bond Fund"]
    with redirect_stdout(io.StringIO()) as out, patch.object(cli, "datetime", Fixed), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(two.encode(), "text/html", cli.SOURCE_URL)):
        assert cli.main(["investment"]) == 0
    assert "Funds skipped (2)" in out.getvalue() and "NZ Cash Fund * (Single Sector)" in out.getvalue()
    odd = KIWI.replace("-3.01%", "?")
    assert invoke("kiwisaver", page=odd)["meta"]["skipped"] == ["Balanced Fund"]
    invoke("kiwisaver", "--fund", "balanced", page=odd, expected=6)
    assert "Defensive" in invoke("investment", "--fund", "cash")["results"][0]["history_note"]
    kiwi = invoke("kiwisaver", page=KIWI)
    assert kiwi["meta"]["catalogue_total"] == 6 and kiwi["meta"]["source_url"] == cli.SOURCES["kiwisaver"]
    assert "benchmark" in kiwi["results"][-1]["history_note"]
    assert kiwi["results"][1]["return_percent"]["10 years annualised"] == -2.07
    invoke("investment", "--fund", "unknown", expected=2)
    invoke("investment", "--fund", "", expected=2)
    invoke("pension", expected=2)
    assert "over 65 days" in invoke("investment", page=PAGE.replace("2024", "2022"))["meta"]["basis"]
    for link in ('<a href="?page=2">Next</a>', '<a rel="nofollow next">More</a>',
                 '<a href="?q=1&amp;page=2">More</a>'):
        invoke("investment", page=PAGE.replace("</html>", link + "</html>"), expected=6)
    for page in ("", PAGE[:-10], PAGE + '<a rel="next">',
                 PAGE.replace("2024", "2025"), PAGE.replace("before tax", "after tax"),
                 PAGE.replace("5 years annualised", "5 years"), PAGE.replace("NZ Cash Fund *", "NZ Cash Fund"),
                 PAGE.replace("svg-dash", "icon"),
                 PAGE.replace("Growth Fund", "Emerging Fund")):
        invoke("investment", page=page, expected=6)
    invoke("kiwisaver", page=KIWI.replace("benchmark", "unknown"), expected=6)
    invoke("investment", failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("investment", failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke("investment", failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
