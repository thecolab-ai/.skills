#!/usr/bin/env python3
"""Offline clinic directory checks."""
import json
from unittest.mock import patch

from smoke_test import PAGE, ROOT, cli, fixture, fixtures, invoke
from contract_test import audit_skill


def check_places():
    for published, query in (("Marsden Park,", "Mārsden–Park"), ("Belrose,", "Belrose"),
                             ("Oak Flats (Shellharbour)", "Oak Flats"), ("Mt Druitt", "Mount Druitt"),
                             ("Mount Kuring-Gai", "Mt. Kuring Gai")):
        page = PAGE.replace("Castle Hill</td>", published + "</td>")
        row, = fixture(0, "--suburb", query, "--postcode", "2154", page=page)["results"]
        assert row["suburb"] == published
    fixture(2, "--suburb", "Shellharbour", page=PAGE.replace("Castle Hill", "Oak Flats (Shellharbour)"))
    fixture(2, "--suburb", "Castle")
    fixture(2, "--suburb", ",")
    page = PAGE.replace("Key Health", "Travel Medicine &amp; Vaccination")
    row, = fixture(0, "--name", "Medicine and Vaccination", page=page)["results"]
    assert row["name"] == "Travel Medicine & Vaccination Castle Hill"
    page = PAGE.replace("Key Health", "Travel Medicine and Vaccination").replace("Newcastle Family", "Randwick")
    assert [r["postcode"] for r in fixture(0, "--name", "&", page=page)["results"]] == ["2154", "2899"]
    assert [r["postcode"] for r in fixture(0, "--name", "and", page=page)["results"]] == ["2154", "2300", "2899"]
    assert fixture(0, "--name", "Medicine an", page=page)["meta"]["returned"] == 1


def check_empty():
    empty = PAGE.split("<tbody>")[0] + "<tbody></tbody>" + PAGE.split("</tbody>")[1]
    fixture(6, page=PAGE + '<a rel="alternate Ne&#120;t" href="?start=20">More</a>')
    fixture(0, page=PAGE + '<a data-rel="next" rel="next-week">Calendar</a>')
    damaged = PAGE.replace("Castle Hill", "C&#xfffd;stle Hill")
    fixture(6, "--suburb", "Castle Hill", page=damaged)
    assert fixture(0, page=damaged)["meta"]["skipped_count"] == 1
    fixture(6, page=empty)
    fixture(0, final=cli.URL + "/")
    fixture(6, final=cli.URL + "?page=2")
    fixture(6, page=PAGE.replace("<tr><th>", "<row><th>"))
    fixture(6, page=empty.replace("</tbody>", "Unavailable</tbody>"))


if __name__ == "__main__":
    check_places()
    check_empty()
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    fixtures()
    for args in (("--invalid",), ("--postcode", "1"), ("--postcode", "9999"), ("--name", ""),
                 ("--suburb", " "), ("--suburb", "Unknown"), ("--name", "Newcastle", "--postcode", "2899")):
        fixture(2, *args)
    for page in ("", PAGE[:-9], PAGE.replace("</table>", ""), PAGE.replace("Phone", "Website"),
                 PAGE.replace("2026", "2099"), PAGE + '<a rel="next">'):
        fixture(6, page=page)
    assert "over a year" in fixture(0, page=PAGE.replace("2026", "2020"))["meta"]["warning"]
    for old in ("(02) 4929", "<td>205 Hunter Street</td>", "Newcastle Family Practice", "2154"):
        page = PAGE.replace(old, "", 1)
        meta = fixture(0, page=page)["meta"]
        assert meta["partial"] and meta["returned"] == 5 and meta["skipped_count"] == 1
        assert meta["skipped"][0].startswith("row ")
        fixture(6, "--name", "missing", page=page)
    for failure, expected in ((cli.nzfetch.FetchError("timeout"), 5),
                              (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == failure.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
