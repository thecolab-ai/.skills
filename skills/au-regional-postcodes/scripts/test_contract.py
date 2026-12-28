#!/usr/bin/env python3
"""Check the regional postcodes against a trimmed public table."""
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
    fixture(BLOCK.replace("All postcodes in Tasmania", "All postcodes in Victoria"), 6,
            "--state", "TAS", "--postcode", "7300")
    for state, postcode, category in (("ACT", "2600", 2), ("NT", "0800", 3), ("OTHER", "2540", 3),
                                      ("NI", "2899", 3), ("WA", "6725", 3), ("SA", "5600", 3), ("TAS", "7300", 3)):
        row, = fixture(BLOCK, 0, "--state", state, "--postcode", postcode)["results"]
        assert row["category"] == category and row["matched_range"] is None
        assert row["postcodes"].startswith("All postcodes")
        data = fixture(BLOCK, 0 if state in ("ACT", "OTHER") else 2, "--postcode", postcode)
        assert row in data["meta"]["conditional_rules"]
    wa, = fixture(BLOCK, 0, "--state", "WA", "--postcode", "6000")["results"]
    assert wa["category"] == 2 and wa["matched_range"] == "6000 to 6038"
    for state in ("“NSW”", "N.S.W.", "N–S–W", "Nēw–South Wales"):
        row, = fixture(BLOCK, 0, "--state", state, "--postcode", "2259")["results"]
        assert row["state"] == "New South Wales" and row["category"] == 2
    places = fixture(BLOCK, 0)["meta"]["category_2_places"]
    assert "Perth" in places and "Wollongong/Illawarra" in places and "Hobart" in places
    for bad, state in ((BLOCK.replace("2259,", "225,"), "New South Wales"),
                       (BLOCK.replace("2259,", "2264,"), "New South Wales"),
                       (BLOCK.replace("4019 to 4022", "4022 to 4019"), "Queensland"),
                       (BLOCK.replace('<sup><strong>*</strong></sup>', '', 1), "Queensland"),
                       (BLOCK.replace("<td>2259, 2264 to 2308, 2500 to 2526, 2528 to 2535 and 2574</td>", ""),
                        "New South Wales")):
        data = fixture(bad, 0)
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total_rows"] == 20
        assert state in meta["warning"] and "Category 2" in meta["warning"]
        assert len(data["results"]) == 19
        fixture(bad, 6, "--postcode", "2000")
    # WA category 3 depends on the category 2 exclusions.
    bad = BLOCK.replace("6000 to 6038", "6000 to ?")
    fixture(bad, 6, "--state", "WA", "--postcode", "6000")
    assert fixture(bad, 0, "--state", "ACT", "--postcode", "2600")["results"][0]["category"] == 2
    rules = fixture(bad, 0, "--postcode", "2600")["meta"]["conditional_rules"]
    assert all(r["state"] != "Western Australia" for r in rules)
    # A damaged exception marker must not conceal overlapping numeric categories.
    overlap = BLOCK.replace("4124, 4125", "4021, 4125").replace('<sup><strong>*</strong></sup>', '', 1)
    fixture(overlap, 6, "--state", "QLD", "--postcode", "4021")
    # An unconditional territory rule conflicts with any numeric entry in the other category.
    fixture(BLOCK.replace("&#160;None", "2600"), 6, "--state", "ACT", "--postcode", "2600")
    fixture(BLOCK.replace("<td>None</td>", "<td>0800</td>"), 6, "--state", "NT", "--postcode", "0800")
    fixture(BLOCK.replace("5 March 2022", "31 February 2022"), 6)
    for changed in ("", BLOCK[:-10],
                    BLOCK.replace("2250 to 2258", "2250 to 2259"),
                    BLOCK.replace("Postcodes</th>", "Codes</th>"), BLOCK.replace("7/10/2026", "24/12/2026"),
                    BLOCK.replace("before", "after"), BLOCK.replace("Queensland", "Victoria"),
                    BLOCK.replace('rowspan="2"', 'rowspan="3"'), BLOCK + '<a rel="next">Next</a>'):
        fixture(changed, 6)
    for args in (("--invalid",), ("--state", "  "), ("--state", "North"),
                 ("--postcode", "ABC1"), ("--postcode", "4023"), ("--postcode", "0800"),
                 ("--state", "NSW", "--postcode", "4019")):
        fixture(BLOCK, 2, *args)
    for failure, expected in ((cli.nzfetch.FetchError("timeout"), 5),
                              (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == failure.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
