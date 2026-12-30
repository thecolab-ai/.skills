"""Offline water report checks and live probe."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/report.html").read_text(encoding="utf-8")


def invoke(page=SAMPLE, code=0, args=(), final=cli.URL):
    out = io.StringIO()
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    data = invoke()
    m, rows = data["meta"], data["results"]
    assert m["returned"] == m["total"] == len(rows) == 7 and not m["partial"] and m["paging_complete"]
    assert m["latest_data"] == "2026-12-23" and m["footer_updated"] == "2026-12-22"
    assert m["age_days"] == 1 and m["measurement_day"] is None
    assert rows[0]["area"] == "Paraparaumu/Waikanae/Raumati" and rows[0]["river_percent"] == 90
    assert rows[1]["area"] == "Ōtaki" and rows[1]["bore_percent"] == 100
    assert [r["litres"] for r in rows[3:]] == [1100000, 800000, 0, 100]
    for old, new, i in (("100% Bore", "90% Bore", 1), ("5% River", "5% Other", 2),
                        ("1,100,000 litres", "1100 m³", 3), ("800,000 litres", "8,0 litres", 4),
                        ("0 litres</td><td>100 litres", "0 litres</td><td>", 6),
                        ("100% Bore", "<del>100% Bore</del>", 1), ("90% River", "9&#xfffd;% River", 0),
                        ("<td>0 litres", "<td hidden>0 litres", 5), ("<td>Waikanae", "<td>Other", 3)):
        partial = invoke(SAMPLE.replace(old, new, 1))
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["results"] == rows[:i] + rows[i+1:]
    for old, new in (("<td>0 litres</td>", ""), ("<td>100 litres", '<td colspan="2">100 litres'),
                     ("<td>0 litres", "<td>0 litres</td><td>1 litres")):
        partial = invoke(SAMPLE.replace(old, new))
        assert partial["meta"]["skipped_count"] == 4 and partial["results"] == rows[:3]
    assert invoke(SAMPLE.replace('rowspan="1"', 'rowspan="0"'))["results"] == rows[3:]
    assert invoke(SAMPLE.replace("<table>", "<table hidden>", 1))["results"] == rows[3:]
    for bad in ("", SAMPLE[:-15], SAMPLE + SAMPLE, SAMPLE.replace("Wednesday", "Thursday"),
                SAMPLE.replace("Wednesday 23", "Friday 25"),
                SAMPLE.replace("Updated 22", "Updated 31"), SAMPLE.replace('id="daily"', 'id="rates"'),
                SAMPLE.replace("</main>", '<a rel="next"></a></main>'), SAMPLE.replace("<tr>", "<tr hidden>"),
                SAMPLE.replace("<table>", "<template><table>").replace("</table>", "</table></template>")):
        invoke(bad, 6)
    invoke(args=("unknown",), code=2)
    invoke(cli.nzfetch.Blocked("403"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = invoke(cli.nzfetch.RateLimited("429", retry_after="50"), 4)
    assert limited["error"]["retry_after"] == "50"


if __name__ == "__main__":
    check_fixtures()
    print("[PASS] fixture dates, columns, units, percentages and failure modes")
    result = cli.lookup([])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
    else:
        assert result["results"] and not result["meta"]["partial"], result.get("error")
        print("[PASS] live readings", len(result["results"]), result["meta"]["latest_data"])
