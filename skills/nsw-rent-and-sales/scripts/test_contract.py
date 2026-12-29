#!/usr/bin/env python3
"""Offline quarter, unit and suppression checks."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, SAMPLES, TODAY, fixtures, workbook


def invoke(code, kind="sales", area="armidale regional", records=None, page=PAGE, body=None, now=TODAY, catalogue=cli.PAGE, final=None):
    _, url, _, _ = cli.release(PAGE, kind, TODAY)
    if body is None:
        body = workbook(kind, SAMPLES[kind] if records is None else records)
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                page if isinstance(page, Exception) else (page.encode(), "", catalogue),
                (body, "", final or url)]):
        clock.now.return_value = datetime.combine(now, datetime.min.time())
        assert cli.main([kind, area, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    invoke(6, page=PAGE + "<a rel = 'NeXt' href='?page=2'>Next</a>")
    invoke(6, catalogue=cli.PAGE.rsplit("/", 1)[0])
    invoke(6, final=cli.release(PAGE, "rent", TODAY)[1])
    data = invoke(0)
    assert data["meta"]["latest_data"] == "2026-06-30" and data["meta"]["median_units"] == "thousands of AUD"
    assert data["results"][2]["count"] == "s" and data["results"][2]["median"] == 473
    rent = invoke(0, "rent", "Balranald")
    assert rent["meta"]["latest_data"] == "2026-09-30" and rent["results"][0]["count"] == "s"
    assert rent["results"][1]["median"] is None and rent["results"][1]["count"] == "-"
    for kind in SAMPLES:
        invoke(2, kind, "Unknown")
        invoke(2, kind, "Total")
        assert "Old report" in invoke(0, kind, now=TODAY.replace(year=2027))["meta"]["warning"]
        invoke(6, kind, now=TODAY.replace(day=14))
        invoke(6, kind, records=SAMPLES[kind][:-1])
        invoke(6, kind, body=b"invalid")
        for idx, col, value in ((1, "A", "changed"), (3, "G", "median"), (8, "C", "Partial")):
            records = deepcopy(SAMPLES[kind])
            records[idx][col] = value
            invoke(6, kind, records=records)
        for idx, col, value in ((7, "J", "1"), (7, "E", "unknown"), (9, "J", "n/a"), (9, "G", "bad")):
            records = deepcopy(SAMPLES[kind])
            records[idx][col] = value
            partial = invoke(0, kind, "Albury", records=records)
            assert len(partial["results"]) == 2 and not partial["meta"]["complete"]
            assert partial["meta"]["skipped"] == 1 and "Albury" in partial["meta"]["skipped_records"][0]
            invoke(6, kind, "Unknown", records=records)
        duplicate = deepcopy(SAMPLES[kind])
        duplicate.insert(8, duplicate[7])
        partial = invoke(0, kind, "Albury", records=duplicate)
        assert partial["meta"]["skipped"] == 2 and len(partial["results"]) == 2
        for idx in (7, 8):
            conflict = list(duplicate)
            conflict[idx] = dict(conflict[idx], J="bad")
            partial = invoke(0, kind, "Albury", records=conflict)
            assert partial["meta"]["skipped"] == 2 and len(partial["results"]) == 2
        duplicate[8] = dict(duplicate[8], D="ALBURY")
        partial = invoke(0, kind, "Albury", records=duplicate)
        assert partial["meta"]["skipped"] == 2 and partial["meta"]["lga_count"] == 4
        no_total = deepcopy(SAMPLES[kind])
        del no_total[4]
        partial = invoke(0, kind, "NSW", records=no_total)
        assert not partial["meta"]["complete"] and "NSW" in partial["meta"]["skipped_records"][0]
        state = invoke(0, kind, "NSW")
        assert state["meta"]["lga_count"] == 4 and len(state["results"]) == 3
        assert state["results"][0]["lga"] == "NSW"
        assert state["results"][0]["count"] == (78496 if kind == "rent" else 31185)
        assert invoke(0, kind, "New South Wales")["results"] == state["results"]
        records = deepcopy(SAMPLES[kind])
        cols = "LMNO" if kind == "rent" else "KLMN"
        records[3].update(zip("KLMNO", cli.EXTRA[kind]))
        for row in records[4:]:
            row.update(zip(cols, ["-.25%", "9.72%", "7.92%", "-"]))
            if kind == "rent":
                row["K"] = "23,134"
        del records[7][cols[0]]
        values = invoke(0, kind, "Albury City Council", records=records)["results"]
        assert values[0]["median_change_quarter"] is None and values[0]["median_change_year"] == "9.72%"
        assert values[1]["median_change_quarter"] == "-.25%" and values[1]["count_change_year"] == "-"
        if kind == "rent":
            assert values[0]["total_bonds_held"] == 23134
        records[3]["K"] = "changed"
        invoke(6, kind, records=records)
    city = invoke(0, "sales", "City of Newcastle")["results"][0]
    assert (city["first_quartile"], city["third_quartile"], city["mean"]) == (825, 1275, 1107)
    assert rent["results"][1]["first_quartile"] is rent["results"][1]["third_quartile"] is None
    house = invoke(0, "rent", "‘Ārmidale–Regional’ LGA")["results"][2]
    assert (house["first_quartile"], house["third_quartile"]) == (450, 533)
    invoke(6, page=PAGE.replace("June 2026", "March 2026"))
    invoke(4, page=cli.nzfetch.Blocked("403"))
    invoke(5, page=cli.nzfetch.FetchError("timeout"))
    assert invoke(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    report["checks"].extend(["quarter_lag", "units", "markers", "grouping", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s Bāy–2026") == cli.plain("Hawkes Bay 2026")
    assert cli.plain(" \u200b’ ") == ""

    raise SystemExit(main())
