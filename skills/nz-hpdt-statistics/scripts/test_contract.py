#!/usr/bin/env python3
"""Check blanks, undated rows, totals, mismatches and source errors offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/annual.html").read_text(encoding="utf-8")


def check(*args, page=PAGE, code=0, year=2005):
    stream = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(stream), \
            patch.object(cli, "fetch_text", side_effect=[page]):
        clock.now.return_value = datetime(year, 12, 31)
        assert cli.main([*args, "--json"]) == code
    result = json.loads(stream.getvalue())
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    url = cli.URL
    for final, code in ((url.rstrip("/") + "/", 0), (url.rstrip("/") + "/maintenance", 6)):
        reply = PAGE.encode(), "text/html", final
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
            data = cli.run(["--year", "2005"])
        assert data.get("error", {}).get("code", 0) == code
    out = check("--year", "2005")
    meta = out["meta"]
    assert meta["total"] == 4 and meta["matched"] == 2 and meta["paging_complete"]
    assert meta["undated_excluded"] == ["Example A"] and meta["latest_data"] == "2005"
    a, b = out["results"]
    assert a["counts"]["Guilty - Conviction"] is None and a["counts"]["Not Completed"] == 3
    assert a["warning"] and b["counts"]["Not Completed"] == 0
    assert [r["year"] for r in check("--profession", "EXAMPLE A")["results"]] == ["2005", "2004"]
    assert check("--year", "2005", "--profession", "Example B")["results"] == [b]


def odd_rows():
    lab = PAGE.replace("Example B", "Medical Laboratory Scientists and Technologists")
    check("--profession", "Medical Laboratory Scientist and Technologist", page=lab)
    duplicates = [PAGE.replace("Example B", "Example A").replace(">3<", f">{bad}<", 1)
                  for bad in ("?", "�", "<b>3</b>")]
    duplicates.append(PAGE.replace("Example A", "Paramedic").replace("Example B", "Paramedics"))
    for duplicate in duplicates:
        dup = check("--year", "2005", page=duplicate, code=6)
        assert dup["meta"]["skipped_count"] == 2
    for label, term in (("Midwives", "midwife"), ("Paramedic", "Paramedics"), ("Nurses", "“nūrse”"),
                        ("Anaesthetic Technician", "Anaesthetic–Technicians")):
        result = check("--profession", term, page=PAGE.replace("Example B", label))
        assert [r["profession"] for r in result["results"]] == [label]
    for damaged in (PAGE.replace(">3<", ">x<", 1), PAGE.replace("<td>2</td>", "", 1),
                    PAGE.replace("Example A</td><td>2", "Example A</td><td>?", 1)):
        out = check("--year", "2005", page=damaged)
        meta = out["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 4
        assert "Example A" in meta["skipped"][0] and out["results"][0]["profession"] == "Example B"
        check("--year", "2005", "--profession", "Example A", page=damaged, code=6)
    dup = check("--year", "2004", page=PAGE.replace("Example B", "Example A"))
    assert dup["meta"]["skipped_count"] == 2 and dup["meta"]["matched"] == 1
    check("--year", "2005", page=PAGE.replace("<td>2</td>", "", 1).replace(">7<", ">1<"), code=6)


def hostile():
    check("--year", "2005", page=PAGE.replace("</html>", "Service <b>unavailable</b></html>"), code=6)
    paged = PAGE.replace("</html>", '<link rel = "nofollow next" href="/more"></html>')
    check("--year", "2005", page=paged, code=6)
    check("--year", "2005", page=PAGE.replace("</html>", "Under maintenance</html>"), code=6)
    check(code=2)
    check("--profession", " ’ ", code=2)
    for args in (["--year", "2006"], ["--year", "04"], ["--profession", "Example"], ["--profession", " "]):
        check(*args, code=2)
    for page in ("", PAGE[:-20], PAGE.replace("Charges Received", "Charges"), PAGE.replace("2004", "2005"),
                 PAGE.replace(">7<", ">9<"), PAGE.replace("Example B", "Example A"), PAGE.replace(">3<", ">x<"),
                 PAGE.replace("</html>", '<a rel="next">Next</a></html>')):
        check("--year", "2005", page=page, code=6)
    check("--year", "2005", year=2004, code=6)
    assert "Stale" in check("--year", "2005", year=2007)["meta"]["note"]
    check("--year", "2005", page=cli.nzfetch.Blocked("403"), code=4)
    check("--year", "2005", page=cli.nzfetch.FetchError("timeout"), code=5)
    err = check("--year", "2005", page=cli.nzfetch.RateLimited("429", retry_after="20"), code=4)
    assert err["error"]["retry_after"] == "20"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    fixtures()
    odd_rows()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
