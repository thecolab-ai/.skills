#!/usr/bin/env python3
"""Exercise historical DOC award parsing offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

assert cli.plain("Arthur’s") == cli.plain("Arthur's") == cli.plain("Arthurs")
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"


def check_fixtures():
    pages = {year: (FIX / (year+".html")).read_text() + "</html>" for year in cli.CHECKS}
    pages["2026"] = pages["2026"].replace("9,200,000", "227,120")
    checks = {"2025": (1, 242640), "2026": (1, 227120)}

    def run(year="2026", args=(), code=0, page=None):
        output = io.StringIO()
        with patch.object(cli, "CHECKS", checks), redirect_stdout(output), \
                patch.object(cli.nzfetch, "fetch_text", side_effect=[pages.get(year) if page is None else page]):
            actual = cli.main([year, *args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        info = data["meta"]
        assert info["retrieved_at"].endswith("Z") and info["source_url"].startswith(cli.BASE)
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert info["source_url"].endswith(year+"/") and info["latest_data"] == year
        assert info["total"] == len(data["results"]) == info["listed"] == 1
        assert info["paging_complete"] and info["round_sum_nzd_ex_gst"] == checks[year][1]
        return data["results"][0]

    row = run(args=["--search", "Pukenui", "--region", "northern–north island"])
    assert row["award_nzd_ex_gst"] == 227120 and row["description"].startswith("Predator control")
    assert run("2025", ["--search", "Te Whara"])["award_nzd_ex_gst"] == 242640
    assert cli.plain("Kōkako") == "kokako"
    run("2024", code=2)
    for args in [["--region", "North"], ["--search", " "], ["--search", "absent"]]:
        run(args=args, code=2)
    for old, new in (("2026", "2025"), ("ex GST", "incl GST"), ("<td>", "<th>"),
                     ("$227,120", "$227,121"), ("TOTAL", ""), ("</html>", ""),
                     ("<tr>", "<hr>"), ("</html>", '<a rel="next"></a></html>'),
                     ("</html>", "<link href='/get-involved/2/' rel='next'></html>")):
        run(code=6, page=pages["2026"].replace(old, new, 1))
    run("2025", code=6, page=pages["2025"].replace("$242,640", "$2,426,400"))
    run(code=6, page=pages["2026"].replace("$227,120", "$9,200,000"))
    run(code=6, page="")
    run(code=4, page=cli.nzfetch.Blocked("challenge"))
    run(code=5, page=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("doc_awards")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
