#!/usr/bin/env python3
"""Offline NZCA parser and lookup contracts."""
import json

from smoke_test import PAGE, ROOT, SAMPLE, SCRIPT, URL, cli, fixtures, run
from contract_test import audit_skill


if __name__ == "__main__":
    result = audit_skill(ROOT)
    fixtures()
    run(0, sheet_url=URL.replace("headers=false&gid=17", "gid=17&headers=false"))
    for final in (URL.split("?")[0], URL.replace("17", "18"), URL.replace("example", "other"), URL + "&gid=17"):
        run(6, sheet_url=final)
    blank = SAMPLE.split("</tr>")[0] + "</tr></tbody></table><script>" + SAMPLE.split("<script>")[1]
    run(6, responses=[PAGE, SCRIPT, blank])
    for args in (("--arrival", "2026-02-29"), ("--ship", " "), ("--port", "missing"),
                 ("--arrival", "2027-02-07"), ("--ship", "Star", "--port", "Nelson")):
        run(2, *args)
    assert "Season has ended" in run(0, "--ship", "Tést–Star", year=2027)["meta"]["warning"]
    visit = run(0, "--arrival", "2027-02-06")["results"]
    assert run(0, "--departure", "2027-02-07", "--port", "Picton")["results"] == visit
    assert run(0, "--on", "2027-02-07")["results"] == visit
    assert run(0, "--on", "2027-02-06")["results"] == visit
    longer = SAMPLE.replace("Sun 07 Feb", "Mon 08 Feb")
    assert run(0, "--on", "2027-02-07", responses=[PAGE, SCRIPT, longer])["results"][0]["sheet_row"] == 6
    run(2, "--on", "2027-02-08")
    run(2, "--departure", "2027-02-07", "--arrival", "2026-12-24")
    for key in ("--on", "--departure"):
        run(2, key, "2027-02-29", responses=[])
    for bad in (SAMPLE.replace("<td>220</td>", "", 1), SAMPLE.replace("Test Star", "T�st Star", 1)):
        meta = run(0, responses=[PAGE, SCRIPT, bad])["meta"]
        assert meta["returned"] == 4 and meta["skipped_count"] == 1
        assert meta["skipped"][0]["sheet_row"] == 2 and meta["skipped"][0]["port"] == "Bluff"
    # A missing leading cell shifts the port or date into a label column.
    for cell in ("Test Star", "Bluff"):
        short = SAMPLE.replace(f"<td>{cell}</td>", "", 1)
        skip, = run(0, responses=[PAGE, SCRIPT, short])["meta"]["skipped"]
        assert skip["sheet_row"] == 2 and not skip["ship"] and not skip["port"]
    run(6, responses=[PAGE, SCRIPT, SAMPLE.replace("</html>", '<a REL = "next">More</a></html>')])
    for responses in ([""], [PAGE, SCRIPT.replace("2026", "2025")],
                      [PAGE, SCRIPT.replace("docs.google.com", "example.invalid")]):
        run(6, responses=responses)
    for broken in ("", SAMPLE[:-15], SAMPLE + '<a rel="next">', SAMPLE.replace("17R3", "17R4"),
                   SAMPLE.replace("Crew", "People"), SAMPLE.replace("<td>Crew</td>", ""),
                   SAMPLE.replace("grid-chunk", ""), SAMPLE.replace("Dec 26", "Dec 24")):
        run(6, responses=[PAGE, SCRIPT, broken])
    for broken in (SAMPLE.replace("Fri 25", "Thu 25"),
                   SAMPLE.replace("1,201", "12,01", 1), SAMPLE.replace("8:00", "24:09"),
                   SAMPLE.replace("Test Star", "", 1), SAMPLE.replace("06 Feb 27", "06 Feb 28")):
        meta = run(0, responses=[PAGE, SCRIPT, broken])["meta"]
        assert meta["partial"] and meta["skipped_count"] == len(meta["skipped"]) > 0
        assert meta["returned"] + meta["skipped_count"] == meta["total"] == 5
    run(6, "--port", "Picton", responses=[PAGE, SCRIPT, broken])
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        data = run(code, responses=[PAGE, SCRIPT, exc])
        assert data["error"].get("retry_after") == exc.retry_after
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
