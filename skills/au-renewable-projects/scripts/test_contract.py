#!/usr/bin/env python3
"""Offline renewable project and command tests."""
import io
import json
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "tests/fixtures/projects.html").read_text()
NOW = date(2026, 12, 23)


def run(code, *args, data=HTML, now=NOW, error=None):
    out = io.StringIO()
    with patch.object(cli, "today", return_value=now), redirect_stdout(out), \
            patch.object(cli, "fetch_text", return_value=data, side_effect=error) as fetch:
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["source_url"] == cli.SOURCE_URL
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    else:
        assert fetch.call_args.args[0] == cli.SOURCE_URL
        assert payload["meta"]["returned"] == len(payload["results"])
    return payload


def fixtures():
    p = run(0)
    assert p["meta"]["latest_data"] == "2026-11-30"
    assert p["meta"]["totals_by_stage"] == {"committed": 1, "approved": 1, "probable": 2}
    station = run(0, "--stage", "approved")["results"][0]
    assert station["approval_date"] == "2026-11-22" and station["accreditation_start"] == "2026-08-13"
    assert station["code"] == "SRPXVCX9" and station["mw"] == "130.013"
    assert run(0, "--name", "KIDSTON")["results"][0]["committed_month"] == "2023-07"
    wind = run(0, "--state", "tas", "--fuel", "wind", "--stage", "probable")["results"]
    assert len(wind) == 1 and wind[0]["mw"] == "224.000" and "approval_date" not in wind[0]
    assert run(0, "--name", "Baldon")["results"][0]["mw"] == "1400.000"
    run(2, "--name", "  ")
    run(2, "--state", "V")
    run(2, "--name", "UNKNOWN")
    run(2, "--fuel", "unknown")
    assert "Stale" in run(0, now=NOW + timedelta(days=70))["meta"]["warning"]
    run(6, now=NOW - timedelta(days=30))
    for bad in ("", HTML[:-12], HTML.replace("probable", "other"), HTML.replace("Installed", "Reported"),
                HTML.replace("130.013", "130.500"),
                HTML.replace(">1</td>", ">2</td>"),
                HTML.replace("chart-title", "unknown", 1), HTML.replace("30 November", "29 November", 1)):
        run(6, "--name", "Kidston", data=bad)
    assert run(0, "--code", "srpxvcx9")["results"] == [station]
    run(2, "--code", "SRPX")
    run(2, "--code", "SRPXVCX9", "--stage", "probable")
    assert run(0, "--state", "New South Wales", "--name", "“Bāldon”")["results"][0]["state"] == "NSW"
    assert (p["meta"]["approved_count"], p["meta"]["approved_mw"]) == (1, "130.0")
    unnamed = HTML.replace(station["name"], "Update/add name in CorrectedPSNames sheet.")
    found = run(0, "--code", station["code"], data=unnamed)
    assert found["results"] == [dict(station, name=None)]
    assert found["meta"]["unnamed_codes"] == [station["code"]] and station["code"] in found["meta"]["warning"]
    run(6, "--name", "CorrectedPSNames", data=unnamed)
    partial = run(0, "--name", "Kidston", data=unnamed)
    assert not partial["meta"]["complete"] and "Partial" in partial["meta"]["warning"]
    assert found["meta"]["complete"]
    broken = unnamed.replace("22/11/2026", "invalid")
    assert run(0, data=broken)["meta"]["skipped_rows"][0]["name"] is None
    padded = HTML.replace("Installed capacity (MW)", "Installed capacity (MW) ")
    assert run(0, data=padded)["results"] == p["results"]
    run(6, data=padded.replace("130.013", "129.000"))
    run(6, data=padded.replace("130.013", "131.000").replace("22/11/2026", "invalid"))
    ambiguous = HTML.replace("&quot;Installed capacity (MW)&quot;",
                             "&quot;Installed capacity (MW) &quot;: &quot;130.013&quot;, &quot;Installed capacity (MW)&quot;")
    assert run(0, data=ambiguous)["meta"]["skipped"] == 1
    assert not run(0, "--stage", "probable", data=unnamed)["meta"]["unnamed_codes"]
    damaged = HTML.replace("22/11/2026", "22/11/2025")
    run(6, data=damaged.replace("130.013", "129.000"))
    assert run(0, data=HTML.replace("130.013", "unavailable"))["meta"]["skipped"] == 1
    for old, new, name in (("1,400.000", "140,0.000", "Baldon"), ("Jul-2023", "Dec-2026", "Kidston"),
                           ("22/11/2026", "22/11/2025", "Horsham")):
        bad = HTML.replace(old, new)
        partial = run(0, data=bad)
        meta = partial["meta"]
        assert meta["returned"] == 3 and not meta["complete"] and "Partial" in meta["warning"]
        assert meta["skipped"] == 1 and name in meta["skipped_rows"][0]["name"]
        assert wind[0] in partial["results"] and "No projects listed" not in meta["warning"]
        run(6, "--name", name, data=bad)
    duplicate = HTML.replace("Bell Bay", "Baldon").replace("TAS", "NSW")
    assert run(0, data=duplicate)["meta"]["skipped"] == 2
    first = HTML.split('raw-data="[', 1)[1].split("}", 1)[0] + "}"
    repeated = HTML.replace(first, first + ", " + first, 1).replace(">130.0</td><td>1<", ">260.0</td><td>2<")
    unique = run(0, "--stage", "approved", data=repeated)
    assert unique["meta"]["skipped"] == 1 and "Horsham Renewable Energy Park" in unique["meta"]["skipped_rows"][0]["name"]
    assert unique["results"] == run(0, "--stage", "approved")["results"]
    out = io.StringIO()
    with patch.object(cli, "today", return_value=NOW), redirect_stdout(out), \
            patch.object(cli, "fetch_text", return_value=repeated):
        assert cli.main([]) == 0
    assert "Skipped approved row 2 | Horsham Renewable Energy Park" in out.getvalue()
    run(4, error=cli.nzfetch.Blocked("blocked"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, error=limited)["error"]["retry_after"] == "60"


# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    import re
    blank = re.sub(r'raw-data="[^"]+"', 'raw-data="[]"', HTML)
    run(6, data=blank)
    zero = blank.replace(">130.0</td><td>1<", ">0.0</td><td>0<")
    data = run(0, data=zero)
    assert data["results"] == [] and "No projects listed" in data["meta"]["warning"]
    run(6, data=re.sub(r'chart-title="[^"]+"', 'chart-title', HTML, count=1))
    run(6, data=zero.replace('</html>', '<a rel="next"></a></html>'))
    mixed = re.sub(r'raw-data="[^"]+"', 'raw-data="[]"', HTML, count=1)
    run(6, data=mixed)
    # Only the approved table has a separate published count and capacity.
    mixed = mixed.replace(">130.0</td><td>1<", ">0.0</td><td>0<")
    data = run(0, "--stage", "approved", data=mixed)
    assert data["results"] == [] and "No projects listed for approved" in data["meta"]["warning"]
    assert run(0, data=mixed)["results"]
    link = '<a href="/document/power-stations-and-projects-committed" download>Data (2.42 KB CSV)</a>'
    absolute = link.replace('href="/', 'href="https://cer.gov.au/')
    for download in (link, absolute):
        run(6, data=zero.replace("</html>", download + "</html>"))


def check_redirects():
    url = cli.SOURCE_URL
    final = url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", final)):
        assert cli.fetch_text(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", "https://cer.gov.au/")):
        try:
            cli.fetch_text(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Lost CER resource")


if __name__ == "__main__":
    check_redirects()
    check_empty()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture project tables, dates, totals, filters and failures")
