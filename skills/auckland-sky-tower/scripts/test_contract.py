#!/usr/bin/env python3
"""Offline ticket and seasonal schedule regression cases."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

from smoke_test import ROOT, SAMPLE, XML, cli, fixture, run
from contract_test import audit_skill


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixture()
    run([], 2, "unknown")
    run([XML, SAMPLE], 0, redirect=lambda url: url.rstrip("/"))
    run([XML, SAMPLE], 6, redirect=lambda url: cli.INDEX)
    run([XML, SAMPLE], 6, redirect=lambda url: cli.URL)
    for link in ('<a rel = next>Next</a>', '<a rel="nofollow next">More</a>',
                 '<a href="?q=1&amp;page=2">More</a>'):
        run([XML, SAMPLE.replace("</html>", link + "</html>")], 6)
    for bad in ("", SAMPLE[:-15], SAMPLE * 2, SAMPLE + '<a rel="next">'):
        run([XML, bad], 6)
    page = SAMPLE.replace("</html>", "<p>The Lookout at 179 metres</p></html>")
    data = run([XML, page], 0)
    row, = data["results"]
    assert "180 m" in data["meta"]["warning"] and "179 m" in data["meta"]["warning"]
    assert "SkyBar R18+" in row["admission_options"]["Sky Tower Admission"]
    assert "215m" in row["admission_options"]["Sky Tower Admission plus Sky Deck"]
    assert row["annual_pass_benefits"] == "Pass holders enjoy 10% off photos, max $8."
    legacy = ("<html><h1>Sky Tower</h1><p>" + row["admission_conditions"] + "</p>"
              + SAMPLE[SAMPLE.index('<h3 class="sc-pt-title">'):])
    old = run([XML, legacy], 0)
    assert "benefits unavailable" in old["meta"]["warning"]
    for key in ("prices", "hours", "closure_notice", "admission_conditions"):
        assert old["results"][0][key] == row[key]
    equivalent = SAMPLE.replace("&#x2013;", "-").replace("Add-on", "“Ādd‑on”")
    assert run([XML, equivalent], 0)["meta"]["skipped_count"] == 0
    for old, new, label in (("$41", "N/A", "Adult (15+)"), ("$2 / $6", "$2", "Sky Deck"),
                            ("$101", "", "Adult Single"), ("20:45", "20:40", "February – March"),
                            ("7:45pm", "7:35pm", "April – September")):
        data = run([XML, SAMPLE.replace(old, new, 1)], 0)
        meta = data["meta"]
        assert meta["skipped_count"] == 1 and label in meta["skipped"][0] and label in meta["warning"]
        assert (meta["price_rows"], meta["hours_rows"]) == ((8, 7) if old.startswith("$") else (9, 6))
    damaged = SAMPLE.replace("<td> $41 </td>", "").replace("9:10am&#x2013;8pm (last entry 7:15pm)", "", 1)
    data = run([XML, damaged], 0)
    assert data["meta"]["skipped_count"] == 2 and data["meta"]["hours_rows"] == 6
    assert data["meta"]["price_rows"] == 8
    with redirect_stdout(io.StringIO()) as out, patch.object(cli, "fetch", side_effect=[XML.replace("2026", "2001"), damaged]):
        assert cli.main([]) == 0
    assert "Rows skipped (2)" in out.getvalue() and "10% off photos" in out.getvalue()
    assert "Sky Tower Admission plus Sky Deck" in out.getvalue()
    for old, new in (("under 2", "under 3"), ("2 adults", "1 adult"),
                     ("3&#x2013;9", "3 9"), ("Mon&#x2013;Thu", "Mon Thu"),
                     ("two months", ""), ("accompanied", ""), ("private events", ""), ("Daily", "Fri"),
                     ("Pass holders enjoy", "Unavailable"), ("plus Sky Deck", "Combo"), ("Pacific/Auckland", "UTC"),
                     ("12-1", "12-2"), ("Annual Pass", "Membership"), ("scope=", "colspan=")):
        assert old in SAMPLE
        run([XML, SAMPLE.replace(old, new, 1)], 6)
    assert "stale" in run([XML.replace("2026", "2024"), SAMPLE], 0)["meta"]["warning"]
    for bad in ("", XML.replace("2026", "2030"), XML.replace("lastmod", "date")):
        run([bad], 6)
    challenge = cli.nzfetch.FetchError("redirect")
    challenge.refused_redirect = "//validate.perfdrive.com/"
    for exc, code in ((challenge, 4), (cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        data = run([XML, exc], code)
        assert data["error"].get("retry_after") == exc.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
