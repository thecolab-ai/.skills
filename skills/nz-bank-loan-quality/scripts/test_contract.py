#!/usr/bin/env python3
"""Check RBNZ S50 without network access."""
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
        return cls(2026, 12, 24, tzinfo=tz)


def fixture():
    # The fixture keeps the total, housing, consumer and all other rows.
    # Repeat the first seven measures for intermediate category layout only.
    lines = (ROOT / "tests/fixtures/summary.html").read_text(encoding="utf-8").splitlines()
    for i in reversed(range(30, 36)):
        lines[i+1:i+1] = lines[7:14]
    return "\n".join(lines)


PAGE = fixture()


def invoke(*args, expected=0, page=PAGE, failure=None, final_url=cli.SOURCE_URL):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "datetime", Fixed), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final_url),
                         side_effect=failure):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_pagination():
    for link in ('<a rel="nofollow NEXT" href="more">More</a>',
                 '<link rel="prev" href="previous">',
                 '<a href="banks-assets-loans-by-asset-quality?page=2">2</a>',
                 '<a href="?page=2">2</a>'):
        invoke(page=PAGE.replace("</html>", link + "</html>"), expected=6)
    invoke(final_url=cli.SOURCE_URL + "?page=2", expected=6)
    invoke(final_url=cli.SOURCE_URL + "?error=unavailable", expected=6)
    invoke(page=PAGE + '<a data-rel="next" href="https://[broken">News</a>')


def check_fixture():
    check_pagination()
    invoke(page="<title>Website unavailable - Reserve Bank of New Zealand - Te Pūtea Matua</title>", expected=6)
    invoke(final_url="https://www.rbnz.govt.nz/", expected=6)
    invoke(final_url=cli.SOURCE_URL.replace(".nz/", ".nz/en/") + "/")
    with patch.object(Fixed, "now", return_value=Fixed(2027, 1, 30, tzinfo=cli.NZ)):
        assert "overdue" in invoke()["meta"]["units_and_scope"]
    data = invoke()
    meta = data["meta"]
    assert meta["latest_data"] == "2026-12-23" and meta["next_release"] == "2027-01-29"
    assert meta["partial"] and meta["total"] == 10 and meta["paging_complete"]
    assert data["results"][-1]["values"]["Impaired loans"] is None
    h = invoke("--purpose", "housing", "--history")
    assert h["meta"]["returned"] == 7 and not h["meta"]["partial"]
    assert h["results"][0]["month"] == "2024-11"
    assert h["results"][-1]["values"]["Total loans"] == 402661
    assert h["results"][-1]["values"]["Non-performing loans ratio (%)"] == 0.5
    assert len(h["results"][-1]["revised_or_new"]) == 7
    assert invoke("--purpose", "consumer")["results"][0]["values"]["Total non-performing loans"] == 69
    assert invoke(page=PAGE.replace("402,661", ".."))["results"][1]["values"]["Total loans"] is None
    assert invoke("--purpose", "Personal consumer")["results"] == data["results"][2:3]
    assert invoke("--purpose", "Housing loans ($m)")["results"] == data["results"][1:2]
    for bad in ("other-", "Housing loans ($b)"):
        invoke("--purpose", bad, expected=2)
    annotated = PAGE.replace(">633<", ">633<sup>1</sup><")
    marked = invoke("--purpose", "housing", page=annotated)
    assert marked["results"][0]["values"]["Impaired loans"] is None
    assert marked["meta"]["skipped"] == ["Housing 2026-11 Impaired loans"]
    assert invoke("--purpose", "‘Commērcial–property’")["results"] == data["results"][4:5]
    assert invoke("--purpose", "All other loans")["results"] == data["results"][-1:]
    variant = PAGE.replace("Non-performing", "Nōn–performing").replace("Housing loans", "‘Housing’ loans")
    assert invoke("--purpose", "Housing", page=variant)["results"] == h["results"][-1:]
    damaged = PAGE.replace("402,661", "402.661")
    partial = invoke(page=damaged)
    assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["partial"]
    assert partial["meta"]["skipped"] == ["Housing 2026-11 Total loans"]
    assert partial["results"][1]["values"]["Total loans"] is None
    assert "Total loans" in partial["results"][1]["unavailable"]
    assert partial["results"][1]["values"]["Impaired loans"] == 633
    assert partial["results"][2:] == data["results"][2:]
    assert not invoke("--purpose", "consumer", page=damaged)["meta"]["partial"]
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "datetime", Fixed), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(damaged.encode(), "text/html", cli.SOURCE_URL)):
        assert cli.main(["--purpose", "housing"]) == 0
    assert "Skipped | 1 | Housing 2026-11 Total loans" in out.getvalue()
    for value in ("633", "1,470", "2,103", "0.5", "139", "776"):
        damaged = damaged.replace(">" + value + "<", ">unknown<")
    invoke("--purpose", "housing", page=damaged, expected=6)
    invoke("--purpose", "cars", expected=2)
    for page in ("", PAGE[:-10], PAGE + '<a rel="next">', PAGE.replace("Sept", "Nov"),
                 PAGE.replace("Impaired loans", "Loans", 1),
                 PAGE.replace("2027-01-29", "2026-12-23").replace("29 January 2027", "23 December 2026"),
                 PAGE.replace("2026-12-23", "2026-12-25").replace("23 December", "25 December"),
                 PAGE.replace("($m)", "($b)", 1), PAGE.replace("<td>616,106</td>", "", 1)):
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
