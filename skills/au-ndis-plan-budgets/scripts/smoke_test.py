#!/usr/bin/env python3
"""Replay extracts, then verify both national rows from the live index."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli


def fixtures():
    sample = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "source-sample.json"
    files = json.loads(sample.read_text(encoding="utf-8"))
    day = date(2026, 9, 30)
    link = cli.ROOT + "/media/4611/download?attachment"
    page = ('<div class="field field-name-field-wysiwyg"><p>Data current as at:&nbsp;30 September 2026</p>'
            '<a href="/media/4611/download?attachment">Participant numbers and plan budgets data '
            'September 2026 (CSV 6.7MB)</a></div></html>')
    assert cli.release(page, "budget", day)[:2] == (day, link)
    for when in (date(2026, 9, 29),):
        try:
            cli.release(page, "budget", when)
        except ValueError:
            continue
        raise AssertionError("Future or stale date accepted")

    def check(code, mode, *args, lines=None, failure=None):
        data = ("\n".join(files[mode] if lines is None else lines) + "\n").encode()
        with patch.object(cli, "release", return_value=(day, link, len(data))), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure or
                             [(page.encode(), "", cli.PAGE), (data, "", link)]):
            doc = cli.lookup([mode, *args, "--json"])
            assert doc.get("error", {}).get("code", 0) == code, doc
            return doc

    result = check(0, "budget", "--state", "nt", "--district", "Barkly", "--age", "0 to 8",
                   "--support", "Capital")["results"][0]
    assert result["active_participants"] == "<11" and result["average_annualised_aud"] is None
    r = check(0, "budget", "--district", "ACT", "--disability", "Other Sensory/Speech")["results"][0]
    assert r["active_participants"] == "<58" and r["average_annualised_aud"] == 15000
    assert check(0, "utilisation", "--disability", "(blank)")["results"][0]["utilisation_pct"] == 0
    assert check(0, "utilisation")["results"][0]["utilisation_pct"] == 74
    assert cli.metrics(["0.00", "<45"], "budget")["average_annualised_aud"] == 0
    for mode, lines in files.items():
        check(6, mode, lines=lines[:-1])
        check(6, mode, lines=["changed", *lines[1:]])
        check(6, mode, lines=[line.replace("SEP", "JUN") for line in lines])
        check(2, mode, "--district", "unknown")
    partial = check(0, "budget", lines=[files["budget"][0], "30SEP2026,error", *files["budget"][1:]])
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
    check(2, "budget", "--sil-or-sda", "No")
    check(4, "budget", failure=cli.nzfetch.Blocked("403"))
    check(5, "utilisation", failure=cli.nzfetch.FetchError("timeout"))
    assert check(4, "budget", failure=cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture privacy, periods, truncation and errors")
    for mode in ("budget", "utilisation"):
        doc = cli.lookup([mode])
        assert len(doc.get("results", [])) == 1
        print("[PASS] live", mode, doc["meta"]["total"], "skipped", doc["meta"]["skipped_count"])
