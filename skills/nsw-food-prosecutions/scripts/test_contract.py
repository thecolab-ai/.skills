#!/usr/bin/env python3
"""Offline register checks with the defendant and address fields removed."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/register.html").read_text()


def run(*args, response=PAGE, code=0):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "fetch_text", side_effect=[response]) as fetch:
        clock.now.return_value = datetime(2026, 12, 24)
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] == cli.SOURCE and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    else:
        assert fetch.call_args.args[0] == cli.SOURCE
    return result


def fixtures():
    data = run("--trade", "ROLLD", "--council", "Pénrith")
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == 2
    row, = data["results"]
    assert row["trade_name"] == "Roll’d Vietnamese" and row["offence_dates"] == "2024-11-18"
    assert row["decision"] == "Guilty, conviction recorded" and row["url"].endswith("/rolld-vietnamese")
    multi = PAGE.replace("2025-06-12", "2024-04-11<br>2024-10-21").replace("Spice Zone", "N/A")
    multi = multi.replace("Guilty, conviction recorded", "One<br>Two</p><p>Three", 1)
    first = run(response=multi)["results"][0]
    assert first["trade_name"] is None and first["decision"] == "One\nTwo\nThree"
    assert first["offence_dates"] == "2024-04-11\n2024-10-21"
    meta = run("--trade", "roll", response=multi)["meta"]
    assert meta["partial"] and meta["unknown_trade_names_before_filter"] == 1


def hostile():
    run("--trade", "  ", code=2)
    run("--council", "unknown", code=2)
    for old, new in [("Council area", "Authority"), ("</html>", ""), ('name="s" value=""', 'name="s" value="x"'),
                     ("</table>", '</table><div class="pager__item">'), ("</tbody>", "<tr></tbody>")]:
        run(response=PAGE.replace(old, new), code=6)
    for old, new in [("2025-06-12", "2027-01-01"), ("2025-06-12", "unknown"), ('headers="view-field-prosecution-notice-desc-', "changed"),
                     ("Guilty, conviction recorded", ""), ("/offences/prosecutions/", "/other/")]:
        meta = run(response=PAGE.replace(old, new, 1))["meta"]
        assert meta["partial"] and meta["returned"] == 1 and meta["skipped"][0]["position"] == 1
    first = PAGE.split("<tbody>")[1].split("</tr>")[0] + "</tr>"
    repeated = PAGE.replace("<tbody>", "<tbody>" + first)
    run("--trade", "spice", response=repeated, code=6)
    data = run("--council", "Penrith", response=repeated)
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 2
    assert [r["position"] for r in data["meta"]["skipped"]] == [1, 2]
    assert data["results"][0]["council"] == "Penrith City Council"
    run(response=PAGE.replace("rolld-vietnamese", "spice-zone"), code=6)
    run(response=cli.nzfetch.Blocked("403"), code=4)
    run(response=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="60")
    assert run(response=limited, code=4)["error"]["retry_after"] == "60"


def check_filters():
    page = PAGE.replace("Blacktown City Council", "MidCoast Council").replace("Penrith City Council", "Mid-Coast Council")
    page = page.replace("Guilty, conviction recorded", "Section 10A on both offences", 1)
    for spelling in ("MidCoast", "Mīd—Coast", "Mid Coast Council"):
        rows = run("--council", spelling, response=page)["results"]
        assert [r["council"] for r in rows] == ["MidCoast Council", "Mid-Coast Council"]
    data = run("--council", "Midcoast", "--decision", "‘Sēction–10a’", response=page)
    assert [r["trade_name"] for r in data["results"]] == ["Spice Zone"]
    run("--trade", "Roll’d", "--decision", "Section 10A", response=page, code=2)
    run("--decision", " ’ ", code=2)
    broken = page.replace("2025-06-12", "unknown")
    meta = run("--decision", "Section 10A", response=broken, code=6)["meta"]
    assert meta["skipped_count"] == 1 and meta["skipped"][0]["trade_name"] == "Spice Zone"
    malformed = page.replace("</td>", "", 1)
    assert run(response=malformed)["meta"]["skipped"][0]["trade_name"] is None
    unnamed = page.replace("Spice Zone", "N/A")
    with patch.object(cli, "fetch_text", return_value=unnamed), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--decision", "section"]) == 0
    assert "Unknown trade names 1" in out.getvalue()


def check_empty_listing():
    import re
    empty = re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", PAGE, flags=re.S)

    run(response=PAGE.replace('</html>', '<a href="/more" rel = "nofollow next">Next</a></html>'), code=6)
    zero = run(response=empty)
    assert zero["results"] == [] and zero["meta"]["total"] == 0
    with patch.object(cli, "fetch_text", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0 and "No prosecutions listed" in out.getvalue()
    for extra in ("Unavailable", "<div>Changed record</div>"):
        run(response=empty.replace("<tbody>", "<tbody>" + extra), code=6)
    run(response="<!--" + empty + "-->", code=6)
    run(response=empty.replace("</html>", "<a rel='next'>Next</a></html>"), code=6)


def check_paged_path():
    for suffix in ("?page=2", "?sort=name&amp;page=2"):
        link = f'<a href="{cli.SOURCE}{suffix}">2</a>'
        run(response=PAGE.replace("</html>", link + "</html>"), code=6)


def check_skipped_trade():
    # A missing closing tag must not pull the next column into the trade label.
    page = PAGE.replace("</td>", "", 1).replace('<td headers="view-field-prosecution-notice-name-',
                                                 '<TD headers="view-field-prosecution-notice-name-', 1)
    page = page.replace('notice-name"></td>', 'notice-name">Omitted party</td>', 1)
    assert "Omitted party" in page
    data = run(response=page)
    assert data["meta"]["skipped"][0]["trade_name"] is None
    assert "Omitted party" not in json.dumps(data)


def check_redirects():
    body = PAGE.encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", cli.SOURCE + "/")):
        assert cli.query([])["results"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", cli.SOURCE + "?s=changed")):
        assert cli.query([])["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    check_paged_path()
    check_skipped_trade()
    check_empty_listing()
    check_filters()
    report = audit_skill(ROOT)
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
