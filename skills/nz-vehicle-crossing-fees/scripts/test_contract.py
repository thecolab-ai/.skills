#!/usr/bin/env python3
"""Offline CLI contract and fee table tests."""
from pathlib import Path

from smoke_test import check_fixtures, invoke, FIXTURES
from contract_test import run_contract_test


def check_answers():
    def page(key):
        return (FIXTURES / (key + ".html")).read_text(encoding="utf-8")

    for key, name in (("waitaki", "Waitaki District Council"), ("kapiti", "“Kāpiti–Coast”"),
                      ("manawatu", "Manawatū District"), ("palmerston-north", "Palmerston North City Council")):
        assert invoke(name, page(key))["results"] == invoke(key, page(key))["results"]
    rights = invoke("kapiti", page("kapiti"))["meta"]["licence"]
    assert "copyright" in rights and "Personal non-commercial use" not in rights
    for key in ("waitaki", "palmerston-north"):
        source = page(key)
        expected = invoke(key, source)["results"]
        for replacement in ("<del>$15.25</del>", "$15.25</td><td>other", "<td>$15.25"):
            result = invoke(key, source.replace("$15.25", replacement, 1))
            assert result["meta"]["skipped"] == [expected[0]["charge"]]
            assert result["results"] == expected[1:]
        invoke(key, source.replace("<table>", "<table hidden>"), 6)
        invoke(key, source.replace("<table>", "<template><table>").replace("</table>", "</table></template>"), 6)
        hidden = source.replace("$15.25", '<span style="visibility: hidden">$15.25</span>', 1)
        assert invoke(key, hidden)["results"] == expected[1:]
        invoke(key, source.replace("<table>", "<!--<table>").replace("</table>", "</table>-->"), 6)
    key = "palmerston-north"
    invoke(key, page(key).replace("<p>", "<p><del>").replace("</p>", "</del></p>"), 6)
    data = invoke(key, page(key).replace("T3", "T2"))
    assert data["meta"]["skipped_count"] == 2 and data["results"][0]["charge"].startswith("T1 ")


if __name__ == "__main__":
    check_fixtures()
    check_answers()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
