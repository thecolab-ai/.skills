#!/usr/bin/env python3
"""Exercise the embedded CER facility table offline."""
from contextlib import redirect_stdout
from datetime import date
from html import escape
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
INDEX = '<a href="' + cli.SLUG + '2024-25"></a><a href="' + cli.SLUG + '2023-24"></a></html>'
TITLE = '<h2>Designated generation facility data 2024–25</h2><p>Information as at 27 February 2026.</p>'


def page(rows):
    return TITLE + '<data-vis-wrapper raw-data="' + escape(json.dumps(rows)) + '"></data-vis-wrapper></html>'


def run(code, *args, index=INDEX, html=page(ROWS), error=None, now=date(2026, 12, 23)):
    out = io.StringIO()
    with patch.object(cli, "today", return_value=now), redirect_stdout(out), \
            patch.object(cli, "fetch_text", side_effect=error or [index, html]) as fetch:
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()[:300]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    else:
        assert fetch.call_args.args[0] == data["meta"]["source_url"] == cli.INDEX + cli.SLUG + "2024-25"
    return data


def fixtures():
    meta = run(0)["meta"]
    assert meta["latest_data"] == "2026-02-27" and meta["financial_year"] == "2024–25"
    assert meta["table_rows"] == 10 and meta["returned"] == meta["total"] == 9
    assert meta["paging_complete"] and not meta["partial"]
    bay, = run(0, "--facility", "bayswater")["results"]
    assert (bay["generation_mwh"], bay["scope1_t"], bay["scope2_t"]) == (15239440, 13289625, 46753)
    out = io.StringIO()
    with patch.object(cli, "today", return_value=date(2026, 12, 23)), redirect_stdout(out), \
            patch.object(cli, "fetch_text", side_effect=[INDEX, page(ROWS)]):
        assert cli.main(["--entity", "AGL", "--fuel", "Black Coal"]) == 0
    assert "54861984 GJ" in out.getvalue() and "grid connected: On" in out.getvalue()
    assert bay["generation_gj"] == 54861984 and bay["grid_connected"] == "On"
    # The original facility schema is still usable without the two extra columns.
    legacy = [{k: v for k, v in row.items() if k not in ("Grid connected", "Electricity production (GJ)")}
              for row in ROWS]
    original = run(0, "--facility", "Bayswater", html=page(legacy))
    assert original["meta"]["partial"]
    assert original["results"] == [dict(bay, generation_gj=None, grid_connected=None,
                                       unknown=["generation_gj", "grid_connected"])]
    assert run(0, "--state", "New South Wales", "--fuel", "Blāck–Coal", "--grid", "nem")["results"] == [bay]
    assert run(0, "--facility", "Facility", "--entity", "“AWF”")["results"][0]["generation_mwh"] == 466392
    run(2, "--entity", "’")
    run(2, "--fuel", "Coal")
    off = dict(ROWS[0], **{"Grid": "Off-grid", "Grid connected": "Off", "Electricity production (GJ)": "-"})
    unknown = dict(ROWS[1], Grid="", **{"Grid connected": "?"})
    sample = page([off, unknown, *ROWS[2:]])
    filtered = run(0, "--grid", "Off grid", html=sample)
    assert filtered["meta"]["skipped"] == 1 and filtered["meta"]["skipped_rows"][0]["name"] == bay["facility"]
    assert filtered["results"][0]["grid_connected"] == "Off" and filtered["results"][0]["unknown"] == ["generation_gj"]
    assert "grid_connected" in run(0, "--facility", "Bayswater", html=sample)["results"][0]["unknown"]
    run(6, "--grid", "SWIS", html=sample)
    a, b = run(0, "--state", "qld", "--facility", "Callide C")["results"]
    assert a["entity"] != b["entity"] and a["note"] == b["note"] and "multiple" in a["note"]
    assert a["total_t"] == b["total_t"] == 3737160
    assert [r["generation_mwh"] for r in run(0, "--facility", "moranbah")["results"]] == [30031, 16674]
    zero, = run(0, "--facility", "Broken Hill Battery")["results"]
    assert zero["generation_mwh"] == 0 and zero["intensity"] == "0.00" and zero["scope1_t"] == 1
    bad = [dict(ROWS[0], **{"Electricity production (MWh)": "1,23", "Primary fuel": ""}), {}, *ROWS[1:]]
    partial = run(0, html=page(bad))
    assert partial["meta"]["skipped"] == 1 and partial["meta"]["partial"]
    assert partial["results"][0]["unknown"] == ["fuel", "generation_mwh"]
    assert partial["results"][1] == bay
    for args in (["--state", "ZZ"], ["--facility", " "], ["--facility", "Corporate Total"],
                 ["--facility", "Bayswater", "--state", "SA"]):
        run(2, *args)
    for html in ("", page(ROWS)[:-2], page(ROWS).replace("Primary fuel", "Changed"),
                 page(ROWS).replace("</html>", '<a rel="next"></a></html>')):
        run(6, html=html)
    run(6, index="<html></html>")
    assert "Stale" in run(0, now=date(2027, 3, 1))["meta"]["warning"]
    run(6, now=date(2026, 2, 26))
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("503"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, error=limited)["error"]["retry_after"] == "60"


# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    args = []
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli, "today", return_value=date(2026, 12, 23)), \
            patch.object(cli, "fetch_text", side_effect=[INDEX, page(ROWS[:0])]), redirect_stdout(out):
            assert cli.main([*args, *flags]) == 0, out.getvalue()[:300]
        text = out.getvalue()
        assert "no facilities listed" in text.lower(), text[:300]
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["retrieved_at"] and data["meta"]["source_url"]
    run(6, "--facility", "zzabsent", html=page([{}, *ROWS]))
    run(6, html=page([{}]))
    link = '<a href="/document/greenhouse-and-energy-information-designated-generation-facility-2024-25-0" download>Data (92.58 KB CSV)</a>'
    absolute = link.replace('href="/', 'href="https://cer.gov.au/')
    for download in (link, absolute):
        run(6, html=page([]).replace("</html>", download + "</html>"))


def check_redirects():
    url = cli.INDEX
    final = "https://cer.gov.au/markets/reports-and-data/annual-nger-data-publication"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", final)):
        assert cli.fetch_text(url) == "page"
    annual = cli.INDEX + cli.SLUG + "2024-25"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page(ROWS).encode(), "text/html", final)):
        try:
            cli.fetch(annual)
        except ValueError:
            pass
        else:
            raise AssertionError("Annual report redirected to index")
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
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture CER production, disclosures and errors")
