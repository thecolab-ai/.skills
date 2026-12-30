#!/usr/bin/env python3
"""Check both source shapes, filters and failures offline."""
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
PAGE = (FIXTURES / "charges.html").read_text()
GOLD = (FIXTURES / "gold.html").read_text()


def run(*args, page=PAGE, failure=None, final=None, expected=0):
    def fetch_page(url, **kwargs):
        if failure:
            raise failure
        return page.encode(), "text/html", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch_page), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)):
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    run("charges", final=cli.BASE.rstrip("/"))
    run("charges", final=cli.BASE + "old", expected=6)
    run("charges", page=PAGE.replace("</html>", '<a href="?page=2">More</a></html>'), expected=6)
    for target in ("/archive/page/2/", "page/2/"):
        run("charges", page=PAGE.replace("</html>", f'<a href="{target}">Next</a></html>'), expected=6)
    run("charges", page=PAGE.replace("</html>", '<a rel="nofollow next" href="/p/2">More</a></html>'), expected=6)
    run("charges", page="<template>" + PAGE.replace("</html>", "</template></html>"), expected=6)
    data = run("charges")
    meta = data["meta"]
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 3
    assert meta["latest_data"] == "2026-12-06T20:26" and "no grace period" in meta["conditions"][0]
    assert "$1 minimum" in meta["conditions"][-1]
    row, = run("charges", "--area", "Oakura")["results"]
    assert row["fees_apply"] == "Free (time restricted)"
    lower, = run("charges", "--area", "LOWER")["results"]
    assert "midnight" in lower["area"] and lower["fees_apply"].startswith("$1.80/hour, 8am")
    assert "over 365" in run("charges", page=PAGE.replace("2026", "2024"))["meta"]["notice"]
    gold = run("supergold", page=GOLD)
    assert gold["meta"]["source_url"] == cli.GOLD and gold["meta"]["latest_data"] == "2026-12-08T00:19"
    assert len(gold["results"][1]["paragraphs"]) == 2 and "paid time" in gold["results"][2]["paragraphs"][0]
    for term in ("unlisted", "  ", "\u0304"):
        run("charges", "--area", term, expected=2)
    run("charges", "--page", "2", expected=2)
    run("supergold", page=GOLD.replace("Centre City", ""), expected=6)
    assert meta["payment_methods"][:2] == ["coins", "paywave"]
    assert meta["payment_notes"] == ["Few meters have the coin payment option."]
    styled = PAGE.replace("<li>coins", '<li class="option">coins').replace("<p>Few", '<p class="note">Few')
    styled_meta = run("charges", page=styled)["meta"]
    assert styled_meta["payment_methods"] == meta["payment_methods"]
    assert styled_meta["payment_notes"] == meta["payment_notes"]
    assert "dashboard" in meta["mobility"] and "time restricted" in meta["mobility"]
    assert run("charges", "--area", "off–street")["results"] == data["results"][1:]
    assert run("charges", "--area", "on-street parking")["results"] == data["results"][:1]
    duplicate = run("charges", page=PAGE.replace("Lower Example<br>Open 7am - midnight", "Upper Example"))
    assert duplicate["meta"]["skipped_count"] == 2 and duplicate["results"] == data["results"][:1]
    conflict = PAGE.replace("Lower Example<br>Open 7am - midnight", "Upper Example").replace("$1.80", "?")
    assert run("charges", page=conflict)["meta"]["skipped_count"] == 2
    run("charges", "--area", "Upper Example", page=conflict, expected=6)
    misplaced = run("charges", page=PAGE.replace("Upper Example", "$99"))
    assert misplaced["meta"]["skipped"] == ["Off street parking row 1"]
    renamed = PAGE.replace("Upper Example", "Upper Example car park")
    assert run("charges", "--area", "“Úpper Example carpark”", page=renamed)["meta"]["returned"] == 1
    extra = GOLD.replace("</div>", "<h4>Other example</h4><p></p></div>")
    partial = run("supergold", page=extra)
    assert partial["results"] == gold["results"] and partial["meta"]["skipped"] == ["Other example"]
    for damaged, name in (("9am-5pm", "Upper Example"), ("$1.80", "Lower Example"),
                          ("<td>Upper Example</td>", "Off street parking row 1")):
        broken = PAGE.replace(damaged, "")
        partial = run("charges", page=broken)
        info = partial["meta"]
        assert info["skipped_count"] == 1 and name in info["skipped"][0]
        assert info["total"] == 3 and info["returned"] == len(partial["results"]) == 2
        run("charges", "--area", "Lower" if damaged == "$1.80" else "Upper", page=broken, expected=6)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(broken.encode(), "text/html", cli.BASE)), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["charges"]) == 0
        assert all(t in out.getvalue() for t in ("Skipped", "row 1", "coin payment option", "dashboard"))
    for old, new in (("coin payment option", ""), ("activate the meter", ""), ("no grace period", ""),
                     ("Fees apply", "New heading"), ("</table>", ""), ("2026", "2028"),
                     ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>')):
        assert old in PAGE
        run("charges", page=PAGE.replace(old, new, 1), expected=6)
    for bad in ("", "Please sign in", PAGE + PAGE):
        run("charges", page=bad, expected=6)
    run("charges", failure=cli.nzfetch.Blocked("403"), expected=4)
    run("charges", failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = run("supergold", failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="40"), expected=4)
    assert limited["error"]["retry_after"] == "40"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
