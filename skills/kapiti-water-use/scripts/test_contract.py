#!/usr/bin/env python3
"""Offline CLI contract and water report tests."""
import io
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixtures, invoke
from contract_test import run_contract_test


def check_history():
    history = """<h2>Waikanae borefield</h2>
    <p>The Waikanae borefield was last used for river recharge on <strong>2&nbsp;May 2025</strong></p>
    <p>The Waikanae borefield was last used for water supply on <strong>1 June 2016</strong>.</p>"""
    page = SAMPLE.replace("</main>", history + "</main>")
    meta = invoke(page)["meta"]
    assert meta["waikanae_borefield_last_used"] == {"river_recharge": "2025-05-02", "water_supply": "2016-06-01"}
    assert not meta["partial"] and meta["returned"] == 7
    for stamp in ("31 June 2016", "24 December 2026", "<del>1 June 2016</del>", "1 June 20<br>16"):
        bad = page.replace("1 June 2016", stamp)
        meta = invoke(bad)["meta"]
        assert meta["waikanae_borefield_last_used"] == {"river_recharge": "2025-05-02"}
        assert meta["partial"] and meta["borefield_skipped_count"] == 1 and meta["borefield_skipped"] == ["water supply"]
        assert meta["returned"] == 7
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "text/html", cli.URL)), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main([]) == 0
        assert "river recharge on 2025-05-02" in out.getvalue() and "Skipped Waikanae borefield dates" in out.getvalue()


if __name__ == "__main__":
    invoke(SAMPLE.replace("</main>", '<a href="?page=2">Next</a></main>'), 6)
    split = invoke(SAMPLE.replace("100 litres", "1<br>00 litres"))
    assert split["meta"]["skipped"] == ["Daily water consumption / Ōtaki"]
    assert split["results"] == invoke()["results"][:-1]
    check_history()
    invoke(SAMPLE, 6, final=cli.URL + "?view=archive")
    assert cli.plain("‘Kāpiti–Coast’") == "kapiti coast"
    assert invoke(SAMPLE.replace("Ōtaki", "Otaki").replace("Paekākāriki", "‘Paekakariki’"))["results"] == invoke()["results"]
    assert "over three days old" in invoke(SAMPLE.replace("Wednesday 23", "Wednesday 16"))["meta"]["note"]

    invoke(SAMPLE.replace("</main>", "<link rel = 'next'></main>"), 6)
    check_fixtures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
