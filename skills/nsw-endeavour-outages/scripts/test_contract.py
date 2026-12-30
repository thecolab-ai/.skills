#!/usr/bin/env python3
"""Offline Endeavour Energy checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
ROWS = json.loads((FIX / "outagecustomerlive.json").read_text())
PLANNED = json.loads((FIX / "plannedoutagecustomer.json").read_text())
STAMP = "2026-12-23T10:59:19+00:00"
NOW = datetime(2026, 12, 23, 11, 5, tzinfo=timezone.utc)


def run(code, *args, kind="unplanned", rows=ROWS, count=77, now=NOW, error=None, groups=None, skipped=(),
        incomplete_area_search=False):
    info = {"data_processed": STAMP, "records_count": str(count)}
    dataset = {"dataset_id": cli.SOURCES[kind], "metas": {"default": info}}
    def response(url, **kwargs):
        if error:
            raise error
        if "/records?" in url:
            offset = int(parse_qs(urlsplit(url).query)["offset"][0])
            return {"total_count": len(rows) if groups is None else groups, "results": rows[offset:offset+100]}
        return dataset if url == cli.BASE + cli.SOURCES[kind] else rows

    out = io.StringIO()
    with patch.object(cli, "now", return_value=now), redirect_stdout(out), \
            patch.object(cli, "read_json", side_effect=response) as fetch:
        actual = cli.main(["--type", kind, *args, "--json"])
    assert actual == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    elif rows:
        meta = payload["meta"]
        assert datetime.fromisoformat(meta["latest_data"]) == datetime.fromisoformat(rows[0]["updated_at"])
        assert meta["complete"] == (not skipped and not incomplete_area_search), meta
        if skipped:
            assert meta["skipped"] == list(skipped) and meta["skipped_count"] == len(skipped)
            assert all(name in meta["warning"] for name in skipped)
        valid = [r for i, r in enumerate(rows, 1) if f"group {i}" not in skipped and r["incident_id"] not in skipped]
        assert meta["total_incidents"] == len({row["incident_id"] for row in valid})
        assert meta["source_rows"] == sum(row["n"] for row in valid)
        assert meta["source_groups"] == len(rows) and meta["paging_complete"]
        assert fetch.call_count == (len(rows)+99)//100
        assert fetch.call_args_list[0].args[0] == meta["source_url"]
        assert "/records?" in meta["source_url"] and "street_name" not in meta["source_url"]
    return payload


def check_incomplete_areas():
    rows = json.loads((FIX / "planned-incomplete-areas.json").read_text())
    kwargs = dict(kind="planned", rows=rows, now=datetime(2026, 12, 29, 7, tzinfo=timezone.utc))
    data = run(0, **kwargs)
    assert len(data["results"]) == 3 and data["meta"]["source_rows"] == 30
    mount_lambie = dict(rows[0], incident_id="Test Mount Lambie", cityname="MOUNT LAMBIE", postcode="2790",
                        customers_affected=rows[0]["n"])
    result = run(0, "--area", "Mount Lambie", **dict(kwargs, rows=[mount_lambie, *rows]),
                 incomplete_area_search=True)
    match, = result["results"]
    assert match["incident_id"] == mount_lambie["incident_id"] and match["area_coverage_complete"]
    assert all(row["incident_id"] in result["meta"]["warning"] for row in rows)
    assert "Other matches may be missing" in result["meta"]["warning"]
    for record, source in zip(data["results"], rows):
        assert not record["area_coverage_complete"]
        assert record["incident_id"] == source["incident_id"] and record["incident_status"] == source["incident_status"]
        assert record["incident_customers"] == source["customers_affected"]
        assert record["start_date_time"] == source["start_date_time"] and record["cause"] == source["cause"]
        assert record["areas"] == [dict(suburb=source["cityname"], postcode=source["postcode"], source_rows=source["n"])]
        assert run(0, "--area", source["cityname"], **kwargs, incomplete_area_search=True)["results"] == [record]
        assert record["incident_id"] in data["meta"]["warning"]
    assert "area coverage" in data["meta"]["warning"].lower()
    run(6, "--area", "Unknown", **kwargs)


def fixtures():
    # A cached catalogue can lag both the grouped feed and its customer count.
    newer = [dict(r, updated_at="2026-12-23 11:20") for r in ROWS]
    assert run(0, rows=newer, now=NOW + timedelta(minutes=26))["meta"]["source_rows"] == 77
    assert run(0, count=76)["meta"]["source_rows"] == 77
    assert run(0)["results"][0]["cause"] is None
    run(6, rows=ROWS[1:], groups=3)
    assert run(0, rows=[dict(ROWS[0], cause="  "), *ROWS[1:]])["results"][0]["cause"] is None
    large = [dict(ROWS[0], incident_id=f"INC {n}") for n in range(101)]
    assert run(0, rows=large)["meta"]["returned"] == 101
    run(6, rows=large, groups=102)
    run(6, rows=[*large[:100], large[0]])
    # A missing ID on the second page must not hide a different refresh.
    run(6, rows=[*large[:100], dict(large[-1], incident_id=None, updated_at="2026-12-23 11:00")])
    split = [*large[:99], *ROWS[1:]]
    shared, = run(0, "--area", "Sāckville 2756", rows=split)["results"]
    assert [a["source_rows"] for a in shared["areas"]] == [70, 3]
    data = run(0, "--area", "sackville")
    assert data["meta"]["returned"] == 1
    incident = data["results"][0]
    assert incident["incident_customers"] == 73 and len(incident["areas"]) == 2
    assert incident["area_coverage_complete"]
    planned = run(0, "--area", "2533", kind="planned", rows=PLANNED, count=22)
    assert planned["results"][0]["incident_customers"] == 19
    run(2, "--area", "Unknown")
    run(2, "--area", " ")
    assert "Stale feed" in run(0, now=NOW + timedelta(hours=1))["meta"]["warning"]
    run(6, now=NOW - timedelta(hours=1))
    run(0, count=78)
    assert "Stale feed" in run(0, rows=[dict(r, updated_at="2026-12-23 10:30") for r in ROWS])["meta"]["warning"]
    run(6, rows=[dict(r, updated_at="2026-12-23 11:10") for r in ROWS])
    assert "Stale feed" in run(0, kind="planned", rows=PLANNED, now=NOW + timedelta(hours=2))["meta"]["warning"]
    reply = json.loads((FIX / "empty.json").read_text())
    empty = run(0, rows=reply["results"], groups=reply["total_count"])
    with patch.object(cli, "read_json", return_value=dict(reply, error="offline")), redirect_stdout(io.StringIO()):
        assert cli.main(["--json"]) == 6
    assert empty["results"] == [] and "No incidents listed" in empty["meta"]["warning"]
    run(6, rows=[], groups=1)
    missing_area = run(0, rows=ROWS[:-1])["results"]
    assert not next(r for r in missing_area if r["incident_id"] == ROWS[-1]["incident_id"])["area_coverage_complete"]
    extra_rows = run(0, rows=[{**ROWS[0], "n": 5}, *ROWS[1:]])["results"]
    assert not next(r for r in extra_rows if r["incident_id"] == ROWS[0]["incident_id"])["area_coverage_complete"]
    run(0, rows=[*ROWS, None], skipped=["group 4"])
    run(0, rows=[*ROWS, dict(ROWS[0], incident_id=" None ")], skipped=["group 4"])
    run(6, rows=[*ROWS[:-1], dict(ROWS[-1], updated_at="2026-12-23 09:00")])
    run(6, rows=[{k: v for k, v in r.items() if k != "cityname"} for r in ROWS])
    for change in ({"customers_affected": 3}, {"cityname": "EBENEZER"}, {"postcode": None},
                   {"updated_at": "bad"}, {"incident_status": "NEW"}):
        broken = [*ROWS[:-1], {**ROWS[-1], **change}]
        data = run(0, rows=broken, skipped=[ROWS[-1]["incident_id"]])
        assert [r["incident_id"] for r in data["results"]] == [ROWS[0]["incident_id"]]
        run(6, "--area", "Sackville", rows=broken)
    run(4, error=cli.nzfetch.Blocked("blocked"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, error=limited)["error"]["retry_after"] == "60"


def details_checks():
    rows = [dict(r, start_date_time="2026-12-23 10:10", end_date_time="1970-01-01 00:00",
                 est_restore_time="2026-12-23 13:15", outage_cause_sub="Wind damage") for r in ROWS]
    for term in ("Sackville 2756", "Sāckville’, NSW–2756"):
        data = run(0, "--area", term, rows=rows)
        record, = data["results"]
        assert record["incident_customers"] == 73 and [a["source_rows"] for a in record["areas"]] == [70, 3]
        assert record["end_date_time"] is None
        for key in ("start_date_time", "est_restore_time", "outage_cause_sub"):
            assert record[key] == rows[-1][key]
            query = parse_qs(urlsplit(data["meta"]["source_url"]).query)
            assert key in query["select"][0] and key in query["group_by"][0]
        assert "no verified zone" in data["meta"]["warning"]
    run(2, "--area", "Sackville 2755", rows=rows)
    for name, value in (("start_date_time", "bad"), ("est_restore_time", "2026-12-23 13:30"),
                        ("outage_cause_sub", ["invalid"])):
        damaged = [*rows[:-1], {**rows[-1], name: value}]
        data = run(0, "--area", "Sackville", rows=damaged)
        item, = data["results"]
        assert item["incident_customers"] == 73 and len(item["areas"]) == 2
        assert item[name] is None and item["withheld_fields"] == [name]
        assert name in data["meta"]["warning"] and item["incident_id"] in data["meta"]["warning"]
        assert item["cause"] == rows[-1]["cause"]
    planned = [dict(r, end_date_time="2026-12-31 06:00", est_restore_time="None") for r in PLANNED]
    record = run(0, "--area", "Jamberoo NSW 2533", rows=planned, kind="planned")["results"][0]
    assert record["end_date_time"] == "2026-12-31 06:00" and record["est_restore_time"] is None
    with patch.object(cli, "grouped", return_value=rows), patch.object(cli, "now", return_value=NOW), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--area", "Sackville"]) == 0
    assert "SACKVILLE 2756 (rows 3)" in out.getvalue() and "Incident customers 73" in out.getvalue()
    assert "Wind damage" in out.getvalue() and "Estimated restoration 2026-12-23 13:15" in out.getvalue()
    assert "1970" not in out.getvalue() and "zone unknown" in out.getvalue()


def page_counts():
    # Live grouped queries count only the rows on each page, even at offset 0.
    first = [dict(ROWS[0], incident_id=f"INC {n}") for n in range(99)] + [ROWS[1]]
    page = dict(total_count=100, results=first)
    last = dict(total_count=1, results=ROWS[2:])
    with patch.object(cli, "read_json", side_effect=[page, last]) as fetch:
        assert cli.grouped("feed?limit=100") == first + ROWS[2:]
        assert fetch.call_args.args[0].endswith("&offset=100")
    with patch.object(cli, "read_json", side_effect=[page, dict(total_count=0, results=[])]) as fetch:
        assert cli.grouped("feed?limit=100") == first and fetch.call_count == 2
    for bad in (page, dict(total_count=2, results=ROWS[2:]), cli.nzfetch.FetchError("down")):
        with patch.object(cli, "read_json", side_effect=[page, bad]), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--json"]) == (5 if isinstance(bad, Exception) else 6)
            assert json.loads(out.getvalue())["results"] == []


def check_duplicate_fields():
    # A second array must never silently erase the first one.
    url = cli.BASE + cli.SOURCES["planned"] + "/records?" + cli.QUERY + "&offset=0"
    empty = json.dumps(dict(total_count=0, results=[])).encode()
    conflict = b'{"results":[{}],' + empty[1:]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(conflict, "application/json", url)):
        try:
            cli.read_json(url)
        except ValueError as exc:
            assert "Duplicate" in str(exc)
        else:
            raise AssertionError("Conflicting arrays accepted")


def check_redirects():
    url = cli.BASE + cli.SOURCES["planned"] + "/records?" + cli.QUERY + "&offset=100"
    body = (FIX / "empty.json").read_text()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (body.encode(), "application/json", url.replace("+", "%20"))
        assert cli.read_json(url) == json.loads(body)
        fetch.return_value = (body.encode(), "application/json", url.replace("&offset=100", ""))
        try:
            cli.read_json(url)
        except ValueError as exc:
            assert "redirect" in str(exc).lower()
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_duplicate_fields()
    check_redirects()
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    details_checks()
    page_counts()
    fixtures()
    check_incomplete_areas()
    print("[PASS] fixture grouped incidents, counts, area filters, freshness and errors")
