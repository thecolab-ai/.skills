#!/usr/bin/env python3
"""Check published LBP table fields offline."""
import json
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/fees.html").read_text(encoding="utf-8")


def offline(*args, page=PAGE, year=2026):
    with patch.object(cli.nzfetch, "fetch_text", return_value=page), patch.object(
            cli.nztime, "now", return_value=datetime(year, 12, 23)):
        return cli.lookup([*args, "--json"])


def fixtures():
    m = offline()["meta"]
    assert m["total"] == m["returned"] == 5 and not m["skipped"] and m["partial"]
    assert m["latest_data"] == "2026-03-02" and m["application_fee"] == "$250.00"
    roof, = offline("--class", "ROOFING")["results"]
    assert [roof[k] for k in cli.FIELDS[1:]] == ["$281.11", "$337.33", "$127.78"]
    combo, single = offline("--class", "carpentry")["results"]
    assert combo["standard_one_aop"] == "$337.33" and "same time" in combo["condition"]
    assert single["standard_multiple_aops"] == "not applicable"
    design, = offline("--class", "design")["results"]
    assert design["streamlined"] is None and design["unknown"][0]["source_text"] == "not appicable"


def hostile():
    for term in (" ", "gasfitting"):
        assert offline("--class", term)["error"]["code"] == 2
    assert offline("--class", "Site", year=2028)["meta"]["warnings"]
    for bad in (PAGE[:-15], PAGE.split("</article>")[0], PAGE.replace("</body>", '<a rel="next" href="?page=2">2</a></body>'),
                PAGE.replace("<table ", "<!-- <table "), PAGE.replace("<table ", "<table hidden "), PAGE.replace("one AoP", "three AoPs"),
                PAGE.replace("include GST", "exclude GST"), PAGE.replace("same time", "different times"),
                PAGE.replace("2026-03", "2027-03"), PAGE.replace("</article>", "Next page</article>"),
                PAGE.replace("</article>", "<a class='next' href='?start=9'>&gt;</a></article>"),
                PAGE.replace("$250.00", "<del>$240.00</del>"), "blocked"):
        result = offline(page=bad)
        assert not result["results"] and result["error"]["code"] == 6
    for name in (cli.COMBINED, cli.COMBINED.title(), "Combined Carpentry and Site AoP 1"):
        page = PAGE.replace(cli.COMBINED, name, 1)
        combo, = offline("--class", "combined", page=page)["results"]
        assert combo["condition"] == cli.CONDITION
        clash = offline("--class", "combined", page=page.replace("$337.33", "$399.00", 1))
        assert clash["meta"]["partial"] and clash["results"][0]["standard_one_aop"] is None
    for bad in ("", "�", "-$99.00", "$4.75.00", "$475.00 $40"):
        partial = offline("--class", "site", page=PAGE.replace("$281.11", bad, 1))
        assert partial["meta"]["partial"] and partial["results"][0]["standard_one_aop"] is None
    for bad in ("<del>Roofing</del>", "Roof�ing", ""):
        result = offline(page=PAGE.replace("Roofing", bad))
        assert result["meta"]["skipped_count"] == 1 and len(result["results"]) == 4
    repeat = offline(page=PAGE.replace("Roofing", "Carpentry"))
    assert repeat["meta"]["skipped_count"] == 2 and repeat["meta"]["returned"] == 3
    for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            result = cli.lookup([])
            assert result["error"]["code"] == code and not result["results"]
            assert result["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    from contract_test import audit_skill

    report = audit_skill(ROOT)
    fixtures()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
