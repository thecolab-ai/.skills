#!/usr/bin/env python3
"""Check the country caps against a trimmed public table."""
from datetime import datetime
import json
from unittest.mock import patch

from smoke_test import BLOCK, ROOT, cli, fixture, fixtures, invoke
from contract_test import audit_skill


if __name__ == "__main__":
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    fixtures()
    fixture(BLOCK.replace("</html>", '<a href="/more" REL = "nofollow NEXT">More</a></html>'), 6)
    fixture(BLOCK, 6, final=cli.URL + "/archive")
    for term in ("Turkiye", "TURKIYE", "Türkıye"):
        assert fixture(BLOCK, 0, "--country", term)["results"][0]["country"] == "Türkiye"
    for term, printed in (("“Tūrkey”", "Türkiye"), ("Czech–Republic", "Czechia"),
                          ("Slovakia", "Slovak Republic"), ("Viet Nam", "Vietnam")):
        page = BLOCK.replace("Argentina", printed) if printed not in BLOCK else BLOCK
        assert fixture(page, 0, "--country", term)["results"][0]["country"] == printed
    details = ("Applications for countries subject to annual caps under the Work and Holiday "
               "(subclass 462) program open each program year on 2 July (Australian Eastern Standard Time). "
               "There are no caps for second or third Work and Holiday visas.")
    info = fixture(BLOCK.replace("<html>", f"<html><p>{details}</p>"), 0)["meta"]
    assert " ".join(info["program_notes"]) == details
    assert "program_notes" not in fixture(BLOCK, 0)["meta"]
    for bad in (BLOCK.replace('<td colspan="1" style="text-align&#58;right;">500</td>', ""),
                BLOCK.replace("Brazil", ""), BLOCK.replace(">500</td>", ">500</td><td>?</td>")):
        data = fixture(bad, 0)
        assert data["meta"]["skipped_count"] == 1 and data["meta"]["partial"]
        assert data["meta"]["total_countries"] == 5 and len(data["results"]) == 4
        assert "row 2" in str(data["warnings"])
        if "Brazil" in bad:
            assert "Brazil" in str(data["warnings"])
        fixture(bad, 6, "--country", "Brazil")
    broken = BLOCK.replace("1,0\u200b00</td>", "1,0\u200b00</td><td>extra</td>")
    assert "India" in str(fixture(broken, 0, "--country", "Brazil")["warnings"])
    # A bad row width must not hide contradictory ballot evidence.
    fixture(broken.replace(cli.BALLOT, "/bad", 1), 6)
    fixture(broken.replace(f'<a href="{cli.BALLOT}">CHECK BALLOT STATUS</a>', "Open", 1), 6)
    fixture(broken.replace("<li>India</li>", ""), 6)
    # An unreadable exact label still takes priority over an alias.
    exact = BLOCK.replace("Brazil", "Turkey")
    assert fixture(exact, 0, "--country", "Turkey")["results"][0]["annual_grant_cap"] == 500
    fixture(exact.replace(">500</td>", ">500</td><td>?</td>"), 6, "--country", "Turkey")
    for value in ("", "5,00", "TBC"):
        page = BLOCK.replace(">500</td>", f">{value}</td>", 1)
        assert fixture(page, 0, "--country", "Brazil")["results"][0]["annual_grant_cap"] is None
        unaffected = fixture(page, 0, "--country", "TURKIYE")
        assert "Brazil" in str(unaffected["warnings"]) and unaffected["results"][0]["annual_grant_cap"] == 100
    assert fixture(BLOCK.replace("paused", "Unknown"), 0)["results"][1]["application_cap_status"] is None
    for changed in ("", BLOCK[:-10],
                    BLOCK.replace("Partner country", "Place"),
                    BLOCK.replace("4/12/2026", "30/6/2026"), BLOCK.replace("4/12/2026", "24/12/2026"),
                    BLOCK.replace("Brazil", "Argentina"), BLOCK.replace("<li>India</li>", ""),
                    BLOCK.replace(cli.BALLOT, "/bad"), BLOCK.replace("48 hours", "72 hours"),
                    BLOCK.replace("colspan=", "rowspan=").replace('rowspan="1"', 'rowspan="2"'),
                    BLOCK + '<a rel="next">Next</a>'):
        fixture(changed, 6)
    fixture(BLOCK.replace("4/12/2026", "1/7/2026"), 6, now=datetime(2026, 7, 1))
    fixture(BLOCK, 2, "--invalid")
    for term in (" ", "Ind", "Atlantis"):
        fixture(BLOCK, 2, "--country", term)
    assert fixture(BLOCK, 2, "--country", "New Zealand")["meta"]["latest_data"] == "2026-12-04"
    for failure, expected in ((cli.nzfetch.FetchError("timeout"), 5),
                              (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == failure.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
