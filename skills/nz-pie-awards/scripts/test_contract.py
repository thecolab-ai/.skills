#!/usr/bin/env python3
"""Check historical results, malformed pages and network errors offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    sample = (ROOT / "tests/fixtures/results.html").read_text(encoding="utf-8")

    def run(args, code=0, reply=sample):
        output = io.StringIO()
        with patch.object(cli, "CATEGORIES", ("Gourmet Meat",)), redirect_stdout(output), \
                patch.object(cli, "PLACES", dict(gold="Gold Award", silver="Silver Award")), \
                patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]):
            actual = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        assert data["meta"]["source_url"].startswith(cli.BASE) and data["meta"]["publisher"]
        assert data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert data["meta"]["total"] == len(data["results"])
        assert data["meta"]["placement_count"] == 2 and data["meta"]["paging_complete"]
        assert data["meta"]["latest_data"] == "2026"
        return data["results"]

    assert len(run([])) == 2
    gold, = run(["--place", "supreme", "--search", "kapiti"])
    assert gold["description"] == "Lamb & rosemary" and gold["place"] == "Gold Award"
    assert run(["--category", "meat", "--search", "lamb and rosemary"]) == [gold]
    silver, = run(["--place", "silver", "--search", "cafe"])
    assert not silver["supreme"] and silver["bakery"] == "Test Café"
    for flag, value in (("--search", "absent"), ("--category", ""), ("--place", "first"),
                        ("--year", "2023"), ("--category", "missing")):
        run([flag, value], 2)
    for old, new in (("2026", "2025"), ("<th>Baker", "<th>Bakery"), ("</html>", ""),
                     ("</html>", "<link href='?p=2' rel=next></html>"),
                     ("</html>", '<a href="?p=2"><span>Next</span></a></html>'),
                     (" Test Bakery ", " Other "), ("Silver Award", "Gold Award"),
                     ("&bull; Steak", ""), ("</tr>", ""), ("</table>", "")):
        run([], 6, sample.replace(old, new, 1))
    run([], 6, "<html></html>")
    run([], 4, cli.nzfetch.Blocked("challenge"))
    run([], 5, cli.nzfetch.FetchError("timeout"))
    assert run([], 4, cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))["retry_after"] == "30"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("awards")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
