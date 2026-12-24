#!/usr/bin/env python3
"""Check season boundaries and trade history against a trimmed table layout."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]


def fixture():
    data = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))

    def row(values, tag="td"):
        return "<tr>" + "".join(f"<{tag}>{v}</{tag}>" for v in values) + "</tr>"

    return (f'<html><h1>{data["heading"]}</h1><table id="historicalTrades">'
            f'<thead>{row(data["columns"], "th")}</thead><tbody>' +
            "".join(row(r) for r in data["examples"]) +
            f'</tbody><tfoot>{row(data["footer"])}</tfoot></table></html>')


def fixture_checks():
    page = fixture()
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        clock.now.return_value = datetime(2026, 12, 23)
        out = cli.run(["--json"])
        a, b = out["results"]
        assert a["water_share_aud_per_ml"] == "1234.50" and b["allocation_ml"] == "0.0"
        assert out["meta"]["latest_data"] == "2026-12-12" and not out["meta"]["partial"]
        assert out["meta"]["total"] == 2 and out["meta"]["retrieved_at"].endswith("Z")
        assert cli.run(["--zone", "6b"])["results"] == [a]
        assert cli.run(["--zone", "6"])["results"] == [b]
        assert cli.run(["--zone", "1A"])["results"] == [a]
        for args in (["--zone", "99"], ["--zone", ""], ["--season", "unknown"]):
            assert cli.run(args)["error"]["code"] == 2
        assert cli.run(["--season", "previous"])["error"]["code"] == 6
        import re
        empty = re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", page, flags=re.S)
        fetch.return_value = empty.replace("14.10", "0.00").replace("2.00", "0.00")
        data = cli.run([])
        assert "error" not in data and data["results"] == []
        assert "No trades listed" in data["meta"]["notice"]
        good = fetch.return_value
        following = '<a rel="next" href="?page=2">More</a>'
        for bad in (good.replace("<tbody>", "<tbody>Unable to load trades"),
                    good.replace("</h1>", "</h1><p>Service unavailable</p>"),
                    good.replace("</table>", "</table>" + following), page.replace("</table>", "</table>" + following)):
            fetch.return_value = bad
            assert cli.run([])["error"]["code"] == 6
        fetch.return_value = page
        clock.now.return_value = datetime(2027, 7, 1)
        assert cli.run(["--season", "previous"])["meta"]["source_url"].endswith("Adjustment=1")
        assert cli.run([])["error"]["code"] == 6
        clock.now.return_value = datetime(2026, 12, 23)
        fetch.return_value = page.replace("14.10", "14.09")
        meta = cli.run([])["meta"]
        assert meta["partial"] and not meta["totals_match_rows"] and meta["season_total_ml"] == "14.09"
        assert cli.run(["--zone", "99"])["error"]["code"] == 2
        fetch.return_value = page.replace("14.10", "24.10")
        assert cli.run(["--zone", "99"])["error"]["code"] == 6
        fetch.return_value = page.replace("$600.00", "unknown")
        out = cli.run([])
        assert out["meta"]["partial"] and out["meta"]["skipped"][0]["row"] == 2 and out["results"] == [a]
        assert cli.run(["--zone", "99"])["error"]["code"] == 6
        body = page.split("<tbody>")[1].split("</tbody>")[0]
        fetch.return_value = page.replace(body, body * 26).replace("14.10", "366.60").replace(" 2.00", " 52.00")
        out = cli.run([])
        assert len(out["results"]) == 52 and not out["meta"]["partial"]
        for bad in (page[:-10], page.replace("From", "Product"), page.replace(body, ""),
                    page.replace("Total<br /> Allocation", "Change"), page * 2):
            fetch.return_value = bad
            assert cli.run([])["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        assert cli.run([])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.run([])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.run([])["error"]["code"] == 5


if __name__ == "__main__":
    from contract_test import audit_skill
    report = audit_skill(ROOT)
    fixture_checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
