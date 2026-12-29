#!/usr/bin/env python3
"""Offline MT PASA report tests."""
import io
import json
import zipfile
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
LINES = (ROOT / "tests/fixtures/availability.csv").read_text().splitlines()
NAME = "PUBLIC_MTPASADUIDAVAILABILITY_202612231800_0000000555657733"
PATH = "/Reports/CURRENT/MTPASA_DUIDAvailability/" + NAME + ".zip"
HTML = f'<html><A HREF="{PATH}"><A HREF="{PATH.replace("1800_", "1500_")}"></html>'
URL = "https://nemweb.com.au" + PATH
NOW = datetime(2026, 12, 23, 22, tzinfo=cli.AEST)


def report(rows):
    lines = LINES[:2] + rows
    for i in range(1, 1093):
        day = NOW.date() + timedelta(days=4 + i)
        lines.append(LINES[2].replace("2026/12/27", day.strftime("%Y/%m/%d")))
    return "\n".join(lines + [f"C,END OF REPORT,{len(lines)+1}"]) + "\n"


CSV = report(LINES[2:-1])


def archive(text):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(NAME + ".CSV", text)
    return buf.getvalue()


def run(code, *args, data=CSV, html=HTML, now=NOW, error=None, index_url=cli.INDEX, report_url=URL, human=False):
    out = io.StringIO()
    replies = [(html.encode(), "text/html", index_url), (archive(data), "application/zip", report_url)]
    with patch.object(cli, "now", return_value=now), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=error or replies) as fetch:
        actual = cli.main(list(args) if human else [*args, "--json"])
    assert actual == code, out.getvalue()[:500]
    if human:
        return out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    else:
        assert fetch.call_args.args[0] == payload["meta"]["source_url"] == URL
    return payload


def fixtures():
    human = run(0, "--duid", "ER01", human=True)
    assert "Recall days" in human and " | 0 | 5\n" in human
    run(6, index_url="https://nemweb.com.au/Reports/Current/")
    run(6, report_url=URL + "?page=2")
    run(6, report_url=URL + "?maintenance=true")
    run(6, html='<link rel="prev" href="?page=1">' + HTML)
    run(6, index_url=cli.INDEX + "?page=2")
    run(6, report_url=URL.replace("1800_", "1500_"))
    run(0, index_url=cli.INDEX.rstrip("/"), report_url=URL.replace("/CURRENT/", "/Current/"))
    run(6, html='<link rel="next" href="?page=2">' + HTML)
    report_header = "\n".join(LINES[:2] + ["C,END OF REPORT,3"])
    empty = run(0, data=report_header)
    assert empty["results"] == [] and empty["meta"]["report_rows"] == 0
    assert "No offers listed" in empty["meta"]["warning"]
    run(6, data=report_header[:-1])
    run(6, data=report_header.replace("PASAAVAILABILITY", "OTHER"))
    payload = run(0)
    meta = payload["meta"]
    assert meta["date"] == "2026-12-27" and meta["last_date"] == "2029-12-23"
    assert meta["latest_data"] == "2026-12-23T18:17:30+10:00"
    assert meta["returned"] == 6 and not meta["partial"] and meta["paging_complete"]
    bw, er = run(0, "--region", "nsw1")["results"]
    assert bw["availability_mw"] == 630 and bw["latest_offer"] == "2026-12-06T08:08:34+10:00"
    assert er["availability_mw"] == 0 and er["unit_state"] == "INACTIVERESERVE"
    assert bw["recall_days"] is None and er["recall_days"] == 5
    assert run(0, "--region", "“Nēw–South Wales”")["results"] == [bw, er]
    assert run(0, "--duid", "“ĒR01”")["results"] == [er]
    assert run(0, "--duid", "CALL–B–2")["results"][0]["duid"] == "CALL_B_2"
    assert run(0, "--region", "Tās")["results"][0]["recall_days"] == 365
    clash = report(LINES[2:-1] + [LINES[4].replace("CALL_B_2", "CALL-B-2")])
    run(2, "--duid", "CALL–B–2", data=clash)
    assert run(0, "--duid", "CALL-B-2", data=clash)["results"][0]["duid"] == "CALL-B-2"
    invalid = run(0, "--duid", "ER01", data=CSV.replace("RESERVE,5,", "RESERVE,?,"))
    assert invalid["meta"]["partial"] and invalid["results"][0]["recall_days"] is None
    for bad in (LINES[3].replace("NSW1", "XXX"), LINES[3].replace("2026/12/27", "bad"), LINES[3][:-2]):
        partial = run(0, data=CSV.replace(LINES[3], bad))
        assert partial["meta"]["partial"] and partial["meta"]["invalid_count"] == 1
        assert partial["meta"]["invalid_rows"] == ["line 4 (ER01)"]
        assert len(partial["results"]) == 5 and partial["results"][0] == bw
    conflict = run(0, data=report(LINES[2:-1] + [LINES[2].replace("NSW1", "SA1")]))
    assert conflict["meta"]["missing_or_duplicate"] == ["BW01"] and len(conflict["results"]) == 5
    assert "conflicting regions" in conflict["meta"]["invalid_rows"][0]
    assert run(0, "--duid", "bw01", "--date", "2028-01-01")["results"] == [bw]
    assert run(0, "--region", "TAS1")["results"][0]["duid"] == "TUNGATIN"
    assert run(0, "--duid", "LYA1")["results"][0]["availability_mw"] == 540
    dup = run(0, data=report(LINES[2:-1] + [LINES[2]]))
    assert dup["meta"]["missing_or_duplicate"] == ["BW01"] and dup["meta"]["returned"] == 5
    for bad in (LINES[2][:-2], LINES[2].replace("NSW1", "XXX")):
        for rows in ([bad] + LINES[2:-1], LINES[2:-1] + [bad]):
            ambiguous = report(rows)
            assert run(0, data=ambiguous)["meta"]["missing_or_duplicate"] == ["BW01"]
            run(6, "--duid", "BW01", data=ambiguous)
    other_day = LINES[2][:-2].replace("2026/12/27", "2026/12/28")
    assert run(0, "--duid", "BW01", data=report([other_day] + LINES[2:-1]))["results"] == [bw]
    later = run(0, "--date", "2029-12-23")
    assert later["meta"]["partial"] and later["meta"]["skipped"] == 5
    bad = run(0, data=CSV.replace(",630,", ",?,").replace("08:08:34", "bad"))
    assert bad["meta"]["partial"] and bad["results"][0]["availability_mw"] is None
    assert bad["results"][0]["latest_offer"] is None and bad["results"][2] == er
    for args in (["--region", "WA"], ["--duid", "NOPE"], ["--date", "bad"],
                 ["--date", "2026-12-26"], ["--date", "2029-12-24"]):
        run(2, *args)
    for html in ("", HTML[:-1], HTML.replace("</html>", '<a href="?page=2"></html>')):
        run(6, html=html)
    for data in ("", CSV[:-3], CSV.replace("PASAAVAILABILITY", "UNKNOWN"),
                 CSV.replace("2027/01/01", "2027/01/02"), CSV.replace("18:00:00", "15:00:00")):
        run(6, data=data)
    assert "Stale" in run(0, now=NOW + timedelta(days=2))["meta"]["warning"]
    run(4, error=cli.nzfetch.Blocked("blocked"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, error=limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture unit offers, dates and errors")
