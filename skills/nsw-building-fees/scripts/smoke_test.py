#!/usr/bin/env python3
"""Check fee terms and component alignment offline, then both live schedules."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    licences, reg = [(fixtures / (name + ".html")).read_text() for name in cli.PAGES]
    now = date(2026, 12, 23)
    records, info = cli.parse(licences, "licences", now)
    assert not info["partial"] and info["latest_data"] == "2026-09-01"
    individual, owner, partnership, add, shared, company, conflict, renewal = records
    assert add["applicant"] == shared["applicant"] == "Individual"
    assert company["applicant"] == conflict["applicant"] == "Company or partnership"
    damaged = licences.replace("<h3>Company or partnership</h3>", "")
    valid, report = cli.parse(damaged, "licences", now)
    assert report["partial"] and len(report["skipped"]) == 2
    assert company not in valid and conflict not in valid and shared in valid
    assert individual["fees"] == ["883", "1654", "2890"]
    assert individual["components"]["processing component"] == ["382"] * 3
    assert owner["fees"] == ["233", "n/a", "n/a"]
    assert partnership["applicant"] == "Partnership" and partnership["fees"][2] == "3787"
    assert renewal["fees"] == ["592", "1422", "2475"]
    assert conflict["warning"] and conflict["fees"] == ["208"]
    records, info = cli.parse(reg, "registration", now)
    assert len(records) == 8 and not info["skipped"]
    assert records[-1]["category"] == "Restoration" and records[-1]["section"] == records[-2]["section"]
    for heading in ("Fees for varying your registration", " Renewing or restoring a registration"):
        damaged = reg.replace(f"<h2>{heading}</h2>", "")
        assert damaged != reg
        try:
            cli.parse(damaged, "registration", now)
        except ValueError:
            continue
        raise AssertionError("Inherited the wrong registration action")
    assert records[1]["spans_all_terms"] and records[1]["fees"] == ["$187"]
    assert "not currently available" in records[1]["item"]
    assert records[2]["fees"] == ["$732", "$1648", "$2746"]
    assert "mandatory learning" in info["conditions"]
    for bad in (licences.replace("382", "", 1), licences.replace(">processing component<", ">other component<", 1)):
        rows, info = cli.parse(bad, "licences", now)
        assert info["partial"] and len(info["skipped"]) == 1 and rows[0] == owner
    rows, info = cli.parse(reg.replace('colspan="3"', 'colspan="2"', 1), "registration", now)
    assert info["partial"] and rows[1] == records[2]
    for bad in ("", licences[:-20], licences.replace("3 year fee", "4 year fee", 1),
                licences.replace("</table>", "", 1), licences.replace("July 2026", "July 2025"),
                licences.replace("2026-09-01", "2099-01-01"), licences.replace("<main>", '<main rel="next">')):
        try:
            cli.parse(bad, "licences", now)
        except ValueError:
            continue
        raise AssertionError("Damaged or expired fees accepted")
    assert cli.lookup(["unknown"])["error"]["code"] == 2
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(reg.encode(), "", cli.PAGES["registration"])), patch.object(cli, "datetime") as clock:
        clock.now.return_value.date.return_value = now
        assert cli.lookup(["registration", "--match", "missing"])["error"]["code"] == 2
        assert cli.lookup(["registration", "--match", "Design practitioner -"])["results"]
        assert cli.lookup(["registration", "--match", "ENGINEER"])["meta"]["returned"] == 8
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            failure = cli.lookup(["registration"])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "30"


def main():
    check_fixtures()
    print("[PASS] fixture: term columns, components, shared cells, dates and outages")
    for topic in cli.PAGES:
        data = cli.lookup([topic])
        if "error" in data:
            if data["error"]["code"] in (4, 5):
                print("[SKIP] live", data["error"]["message"])
                continue
            print("[FAIL] live", data["error"])
            return 1
        m = data["meta"]
        assert m["paging_complete"] and data["results"]
        print("[PASS] live", topic, m["fee_period"], m["tables"], "tables", m["returned"], "items", m["skipped"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
