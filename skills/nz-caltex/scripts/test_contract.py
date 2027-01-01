#!/usr/bin/env python3
"""Offline checks for site selection, location and missing data."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, SAMPLE, EDIT, fixtures
from contract_test import audit_skill


def check(args, code=0, source=SAMPLE, minimum=3):
    output = io.StringIO()
    with patch.object(cli, "MIN_SITES", minimum), patch.object(cli, "fetch_text", side_effect=[source]), \
            redirect_stdout(output):
        assert cli.main(args) == code, output.getvalue()
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    fixtures()
    args = ["--service", "Trailer hire"]
    for fmt in (["--json"], ["--format", "json"], ["--format=json"]):
        data = check(args + fmt)
        assert data["meta"]["total"] == 3 and data["meta"]["paging_complete"]
        row, = data["results"]
        assert row["station_type"] == "Service station" and row["last_edited_utc"] == "2024-05-31T22:00:00+00:00"
        check(["--query", ""] + fmt, 2)
        check(args + fmt, 5, cli.nzfetch.FetchError("timeout"))
    geo = check(["--bbox", "176,-40,177,-39", "--format", "geojson"])
    pt, = geo["features"]
    assert pt["geometry"] == {"type": "Point", "coordinates": [176.25, -39.01]}
    empty = check(["--bbox", "170,-46,171,-45", "--format=geojson"])
    assert empty["features"] == [] and empty["meta"]["total"] == 3
    assert "No matching listings" in empty["meta"]["notice"]
    empty = check([*args, "--kind", "truck-stop", "--json"])
    assert empty["results"] == [] and empty["meta"]["returned"] == 0
    for bad in ([], ["--query", "nowhere"], ["--service", "lpg"], ["--kind", "car"], ["--bbox", "1,nan,3,4"]):
        check([*bad, "--json"], 2)
    query = [*args, "--json"]
    old = check(query, source=SAMPLE.replace(EDIT, "2001-01-01T05:30:00+13:00"))
    assert "180 days" in old["meta"]["notice"]
    check(query, 6, minimum=cli.MIN_SITES)
    for old, new in (("</html>", ""), ("Find a station", "Unknown"), ("station/east", "station/sample"),
                     ("174.25", "nan"), ("174.25", "200"), ("Tuesday", "Monday"),
                     ("opening_hours", "hours"), ("services", "items"),
                     ("2024-06", "2080-06"), ("+12:00", ""), ("stations", "items"),
                     ("</html>", '<link rel="next"></html>')):
        assert old in SAMPLE
        check(query, 6, SAMPLE.replace(old, new))
    check(query, 4, cli.nzfetch.Blocked("403"))
    limited = check(query, 4, cli.nzfetch.RateLimited("429", retry_after="15"))
    assert limited["error"]["retry_after"] == "15"


def check_details():
    extra = '"phone":"03 0000000","fuels":[{"name":"Regular"}],"pay_at_pump_247":1,'
    source = SAMPLE.replace('"services":', extra + '"services":', 1)
    row, = check(["--kind", "service-station", "--format", "geojson"], source=source)["features"]
    assert row["properties"]["phone"] == "03 0000000" and row["properties"]["listed_fuels"] == ["Regular"]
    assert row["properties"]["pay_at_pump_247"] is True
    truck, = check(["--service", "AdBlue", "--json"])["results"]
    assert truck["closure_notice"] and truck["weekly_hours"] is None
    assert truck["phone"] is None and truck["pay_at_pump_247"] is None and truck["listed_fuels"] == []
    with patch.object(cli, "MIN_SITES", 3), patch.object(cli, "fetch_text", return_value=source), \
            redirect_stdout(io.StringIO()) as output:
        assert cli.main(["--query", "Sample"]) == 0
    assert all(t in output.getvalue() for t in ("03 0000000", "Listed fuels: Regular", "24/7 pay at pump"))

    source = SAMPLE.replace('"Region"', '"Manawatu-Wanganui"', 2).replace('"Region"', '"Manawatū-Whanganui"')
    source = source.replace('"Example"', '"Wanganui"', 1).replace('"Example"', '"Whanganui"', 1)
    for query, n in (("Manawatū–Whanganui", 3), ("Manawatu-Wanganui", 3), ("Whanganui", 2), ("Wanganui", 2)):
        assert check(["--query", query, "--json"], source=source)["meta"]["returned"] == n


def check_prefix():
    source = SAMPLE.replace('"Region"', '"Manawatu-Wanganui"', 2).replace('"Example"', '"Wanganui"', 1)
    for query in ("Wāngan", "Manawatū–Wang"):
        assert check(["--query", query, "--json"], source=source)["meta"]["returned"] == 2


def check_duplicate():
    source = SAMPLE.replace("station/east", "station/sample").replace("Temporarily closed", "")
    check(["--query", "Sample", "--json"], 6, source)


def check_bad_reply():
    check(["--query", "Sample", "--json"], 6, cli.nzfetch.UnexpectedReply("HTTP 404"))


def check_blank_query():
    check(["--query", "&nbsp;", "--json"], 2)


def check_partial():
    for bad in (SAMPLE.replace("Temporarily closed", ""), SAMPLE.replace("175.25", "nan"),
                SAMPLE.replace('"services": [{"name": "AdBlue Diesel Exhaust Fluid"}]', '"fuels":false,"services":[]')):
        partial = check(["--query", "Sample", "--json"], source=bad)
        meta = partial["meta"]
        assert meta["skipped_count"] == 1 and meta["skipped"] == ["Sample East (Truck stop)"]
        assert meta["total"] == 3 and meta["returned"] == 2 and "Sample East" in meta["notice"]
        for args in (["--query", "East"], ["--service", "AdBlue"], ["--bbox", "170,-46,171,-45"]):
            assert check([*args, "--json"], 6, bad)["meta"]["skipped"] == meta["skipped"]
    bad = SAMPLE.replace('"stations":[', '"stations":[null,')
    assert check(["--kind", "truck-stop", "--json"], source=bad)["meta"]["skipped"] == ["record 1"]


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    import re
    empty = re.sub(r'(?<="stations":)\[.*?\](?=,"title":"Find a station")', "[]", SAMPLE, flags=re.S)
    check(["--query", "sample", "--json"], 6, empty)
    for final, status in ((cli.URL + "/", 0), (cli.URL + "/other", 6)):
        with patch.object(cli, "MIN_SITES", 3), patch.object(cli.nzfetch, "fetch_bytes",
                                                            return_value=(SAMPLE.encode(), "", final)):
            assert cli.read(["--service", "Trailer hire"]).get("error", {}).get("code", 0) == status
    for broken in ("<link rel='next'>" + empty, empty.replace("stations", "items"), empty.replace("filterOptions", "total"),
                   empty.replace("};</script>", ',"total":3};</script>')):
        check(["--query", "sample", "--json"], 6, broken)


if __name__ == "__main__":
    check_prefix()
    check_duplicate()
    check_bad_reply()
    check_blank_query()
    check_empty()
    check_details()
    check_partial()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    main()
    print("[PASS] fixture services, combined filters, malformed pages and network errors")
