#!/usr/bin/env python3
"""Exercise Access Canberra fee tables and check the published schedule."""
import argparse
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def exercise_fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    page = ("<html><h1>Driver licence fees</h1><main><h3>Fees</h3>" + sample["as_at"]
            + "".join(sample["tables"]) + "</main></html>")

    def run(code, group, data=page, error=None):
        output = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
                patch.object(cli, "fetch_text", return_value=data, side_effect=error):
            clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
            assert cli.main(["--json", group]) == code, output.getvalue()
        result = json.loads(output.getvalue())
        assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.URL
        if code:
            assert not result["results"] and result["error"]["code"] == code
        return result

    meta = run(0, "all")["meta"]
    assert meta["total"] == meta["returned"] == 17 and meta["paging_complete"]
    assert meta["latest_data"] == "2026-07-01" and meta["currency"] == "AUD"
    assert run(0, "full")["results"][1]["fee_aud"] == "$270.70"
    assert run(0, "learner")["results"][-1]["fee_aud"] == "$32.40"
    cancel = run(0, "assessment")["results"][-1]
    assert cancel["fee_aud"] == "$21.70" and "deducted" in cancel["item"]
    lost, faulty = run(0, "replacement")["results"]
    assert "non-refundable" in lost["item"] and faulty["fee_aud"] == "Nil"
    for value in ("TBC", "", "<del>$503.80</del>", '<span hidden>$503.80</span>',
                  '<span style="visibility: collapse">$503.80</span>', '<template>$503.80</template>'):
        damaged = page.replace("$503.80", value, 1)
        history = run(0, "history", damaged)
        assert history["results"][0]["fee_aud"] == "$31.90"
        partial = run(0, "all", damaged)["meta"]
        assert partial["total"] == 17 and partial["returned"] == 16 and partial["partial"]
        assert partial["skipped_count"] == 1 and partial["skipped"][0]["item"] == "Full licence valid for 10 years"
        assert partial["skipped"][0]["group"] == "full"
    run(6, "history", page.replace("$31.90", "TBC"))
    # Commented-out fees must never appear in the visible schedule.
    history = sample["tables"][-1]
    commented = history.replace("<tbody>", "<tbody><!--").replace("</tbody>", "--></tbody>")
    run(6, "history", page.replace(history, commented))
    run(2, "unknown")
    for bad in ("", page.replace("<table>", "<table hidden>", 1), page[:-8], page.replace("2026", "2027"),
                page.replace("Fee</th>", "Other</th>"), page.replace("</tr>", "", 2),
                page.replace(sample["tables"][2], ""),
                page.replace("</html>", '<a rel="next">More</a></html>')):
        run(6, "all", bad)
    run(4, "full", error=cli.nzfetch.Blocked("403"))
    run(5, "full", error=cli.nzfetch.FetchError("timeout"))
    assert run(4, "full", error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"


if __name__ == "__main__":
    exercise_fixtures()
    try:
        data = cli.lookup(argparse.Namespace(group="all"))
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        assert {r["group"] for r in data["results"]} == set(cli.GROUPS)
        print("[PASS]", len(data["results"]), "entries", data["meta"]["latest_data"])
