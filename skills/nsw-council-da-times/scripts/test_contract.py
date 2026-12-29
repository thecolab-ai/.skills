#!/usr/bin/env python3
"""Offline command and source contracts."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


def check_tables():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    page = "".join(sample) * 2 + "</html>"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (page.encode(), "text/html", cli.URL)
        _, meta = cli.lookup(cli.arguments(["--month", "2026-07"]))
        assert "over 60 days" in meta["warning"]
        for query in ("City of Blacktown", "Blacktown City Council", "“Blācktown”–Council"):
            rows, meta = cli.lookup(cli.arguments(["--council", query]))
            assert [r["council"] for r in rows] == ["Blacktown"]
        assert smoke_test.run("--council", "City of Black")[0] == 2

        # A compact version of the fourth column button and its associated panel.
        button = '<button class="js-open-dialog-7-cl--dialog-2"></button>'
        panel = ('<div role="dialog" id="7-cl--dialog-2"><table>'
                 '<p>Council</p><p>Blacktown</p><p>Average lodgement days</p><p>6</p>'
                 '<p>Average assessment days</p><p>112</p>'
                 '<p>Average RSDA assessment referral days</p><p>1,029</p></table></div>')
        newest = sample[0].replace('112</td> <td class="text-center">',
                                   '112</td> <td class="text-center">' + button)
        detailed = (newest + panel + sample[1]) * 2 + "</html>"
        for value, expected in (("1,029", 1029), ("0", 0), ("", None)):
            fetch.return_value = (detailed.replace("1,029", value).encode(), "text/html", cli.URL)
            rows, meta = cli.lookup(cli.arguments(["--council", "black"]))
            assert rows[0]["average_rsda_assessment_referral_days"] == expected
            assert meta["skipped_count"] == 0
            with redirect_stdout(io.StringIO()) as output:
                cli.display(rows, meta)
            shown = "unknown" if expected is None else str(expected)
            assert f"RSDA assessment referral {shown}" in output.getvalue()
            july, _ = cli.lookup(cli.arguments(["--council", "black", "--month", "2026-07"]))
            assert july[0]["average_rsda_assessment_referral_days"] is None

        # Details are optional. A failed link or a referral conflict cannot erase
        # the two independently verified summary columns.
        for bad in (detailed.replace("1,029", "1,29"), detailed.replace(panel, ""),
                    detailed.replace("1,029", "1,028", 1),
                    detailed.replace("<p>Blacktown</p>", "<p>Other</p>"),
                    detailed.replace("<p>112</p>", "<p>113</p>")):
            fetch.return_value = (bad.encode(), "text/html", cli.URL)
            code, out = smoke_test.run("--council", "Blacktown")
            assert code == 0 and out["results"] == [dict(
                council="Blacktown", average_lodgement_days=6, average_assessment_days=112,
                average_rsda_assessment_referral_days=None)]
            assert out["meta"]["skipped_count"] == 0
            assert out["meta"]["unverified_referrals"] == ["Blacktown"]
            assert "Blacktown" in out["meta"]["warning"]
        styled = detailed.replace("<tbody>", '<tbody class="rows">').replace(
            'role="dialog" id=', 'role="dialog" aria-modal="true" id=')
        fetch.return_value = (styled.encode(), "text/html", cli.URL)
        code, out = smoke_test.run("--council", "Blacktown")
        assert code == 0 and out["results"][0]["average_rsda_assessment_referral_days"] == 1029
        assert out["meta"]["unverified_referrals"] == []

        for bad in (page.replace(">112<", ">113<", 1), page.replace(">112<", ">n/a<"),
                    page.replace('data-loop-index="Blacktown"', "")):
            fetch.return_value = (bad.encode(), "text/html", cli.URL)
            code, out = smoke_test.run()
            assert code == 0 and [r["council"] for r in out["results"]] == ["Balranald", "Walgett"]
            meta = out["meta"]
            assert meta["skipped_count"] == 1 and meta["skipped"] == ["Blacktown"]
            assert "Blacktown" in meta["warning"] and meta["council_count"] == 3
            assert smoke_test.run("--council", "Blacktown")[0] == 6
        truncated = page.replace('<tr data-loop-index="Blacktown"> <td>Blacktown</td> <td>6</td> '
                                 '<td>112</td> <td class="text-center"></td></tr>', '')
        fetch.return_value = (truncated.encode(), "text/html", cli.URL)
        assert smoke_test.run()[1]["meta"]["skipped"] == ["Blacktown"]
        fetch.return_value = (page.replace("Walgett", "Blacktown").encode(), "text/html", cli.URL)
        assert smoke_test.run()[1]["meta"]["skipped"] == ["Blacktown"]
        fetch.return_value = (page.replace("<td>0</td>", "").encode(), "text/html", cli.URL)
        assert smoke_test.run("--month", "2026-07")[1]["meta"]["skipped"] == ["Walgett"]
        assert smoke_test.run()[1]["meta"]["skipped_count"] == 0


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bāy–2026") == cli.plain("Hawkes Bay 2026")
    assert cli.plain(" \u200b’ ") == ""

    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        smoke_test.fixtures()
        check_tables()
        result["checks"].append("snapshot_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
