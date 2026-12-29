#!/usr/bin/env python3
"""Offline battery and command tests."""
import io
import json
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "tests/fixtures/batteries.html").read_text()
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
    assert p["meta"]["latest_data"] == "2026-09"
    assert p["meta"]["totals_by_stage"] == {"committed": 2, "in-service": 6}
    service, committed = run(0, "--name", "mortlake")["results"]
    assert service["completion_date"] == "2026-08-19" and service["storage_mwh"] == "650.00"
    assert committed["committed_month"] == "2026-09" and committed["storage_mwh"] == "1350.00"
    assert service["power_mw"] == committed["power_mw"] == "300.00"
    nt = run(0, "--stage", "in-service", "--state", "nt")["results"]
    assert [r["postcode_raw"] for r in nt] == ["0850", "822"]
    stages = run(0, "--name", "Hornsdale", "--state", "SA")["results"]
    assert [r["storage_mwh"] for r in stages] == ["129.00", "64.50"]
    run(2, "--name", "  ")
    run(2, "--state", "V")
    run(2, "--name", "UNKNOWN")
    run(2, "--stage", "approved")
    assert "Stale" in run(0, now=NOW + timedelta(days=70))["meta"]["warning"]
    run(6, now=NOW - timedelta(days=150))
    for bad in ("", HTML[:-12], HTML.replace("Committed battery", "Other"), HTML.replace("MWh", "GWh"),
                HTML.replace("chart-title", "unknown", 1)):
        run(6, "--name", "Mortlake", data=bad)

    channel, = run(0, "--postcode", "0822", "--state", "Northern Territory",
                   "--name", "“Dārwin–Katherine”", "--stage", "In service")["results"]
    assert channel["postcode_raw"] == "822" and channel["storage_mwh"] == "35.00"
    assert run(0, "--postcode", "822")["results"] == [channel]
    assert run(0, "--state", "South Australia")["results"] == stages
    run(2, "--postcode", "82")
    run(2, "--postcode", "0822", "--stage", "committed")
    malformed = HTML.replace("&quot;Hornsdale Power Reserve&quot;", "[123]", 1)
    skipped, = run(0, data=malformed)["meta"]["skipped_rows"]
    assert skipped["row"] == 1 and skipped["name"] is None
    for old, new, name in (("129.00", "NaN", "Hornsdale"), ("5.68", "0.68", "Katherine Solar"),
                           ("Apr-2026", "Oct-2026", "Owen Springs"), ("31/12/2022", "31/12/2026", "Katherine Solar")):
        bad = HTML.replace(old, new)
        partial = run(0, "--name", "Mortlake", data=bad)
        meta = partial["meta"]
        assert partial["results"] == [service, committed] and not meta["complete"]
        assert meta["skipped"] == 1 and name in meta["skipped_rows"][0]["name"]
        assert meta["total"] == 7 and "Partial" in meta["warning"]
    run(6, "--name", "Katherine Solar", data=bad)
    earlier = run(0, data=HTML.replace("September 2026", "August 2026"))
    assert earlier["meta"]["skipped"] == 2 and earlier["meta"]["returned"] == 6
    conflict = run(0, data=HTML.replace("Power Reserve Stage 2", "Power Reserve"))
    assert conflict["meta"]["skipped"] == 2 and not any("Hornsdale" in r["name"] for r in conflict["results"])
    first = HTML.split('raw-data="[', 1)[1].split("}", 1)[0] + "}"
    repeated = HTML.replace(first, first + ", " + first, 1)
    unique = run(0, "--stage", "in-service", data=repeated)
    assert unique["meta"]["skipped"] == 1 and "Hornsdale Power Reserve" in unique["meta"]["skipped_rows"][0]["name"]
    assert unique["results"] == run(0, "--stage", "in-service")["results"]
    out = io.StringIO()
    with patch.object(cli, "today", return_value=NOW), redirect_stdout(out), \
            patch.object(cli, "fetch_text", return_value=repeated):
        assert cli.main([]) == 0
    assert "Skipped in-service row 2 | Hornsdale Power Reserve" in out.getvalue()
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
    empty = re.sub(r'raw-data="[^"]+"', 'raw-data="[]"', HTML)
    args = []
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli, "today", return_value=NOW), \
            patch.object(cli, "fetch_text", return_value=empty), redirect_stdout(out):
            assert cli.main([*args, *flags]) == 0, out.getvalue()[:300]
        text = out.getvalue()
        assert "no projects listed" in text.lower(), text[:300]
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["retrieved_at"] and data["meta"]["source_url"]
    mixed = re.sub(r'raw-data="[^"]+"', 'raw-data="[]"', HTML, count=1)
    with patch.object(cli, "today", return_value=NOW), \
            patch.object(cli, "fetch_text", return_value=mixed), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--json"]) == 0
        data = json.loads(out.getvalue())
        assert data["results"] and "No projects listed for in-service" in data["meta"]["warning"]
    run(6, data=empty.replace('raw-data="[]"', 'raw-data="null"', 1))
    run(6, data=re.sub(r'chart-title="[^"]+"', 'chart-title', HTML, count=1))
    run(6, data=empty.replace('</html>', '<a rel="next"></a></html>'))
    link = '<a href="/document/utility-scale-battery-storage-systems-service" download>Data (5.39 KB CSV)</a>'
    absolute = link.replace('href="/', 'href="https://cer.gov.au/')
    for download in (link, absolute):
        run(6, data=empty.replace("</html>", download + "</html>"))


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
    print("[PASS] fixture battery tables, dates, totals, filters and failures")
