#!/usr/bin/env python3
"""Check rate groups, fare exceptions, equipment and refusal handling."""
from contextlib import redirect_stdout
import io
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(page, expected, *args):
    reply = (page.encode(), "text/html", cli.URL) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()[:300]
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert fetch.call_count == (page is not None)
        return data


def checks():
    # The standard library may have no system timezone database.
    subprocess.run([sys.executable, "-S", "-c",
                    'from smoke_test import cli, fixture; cli.parse(fixture(), "bags")'],
                   cwd=Path(__file__).parent, env={**os.environ, "PYTHONTZPATH": ""}, check=True, timeout=15)
    page = fixture()
    check(None, 2, "bags", "Auckland")
    check(None, 2, "equipment", "bike box")
    data = check(page, 0, "bags", "Kaitaia")
    meta = data["meta"]
    assert meta["total"] == 1 and meta["listed"] == 2 and meta["paging_complete"]
    assert meta["latest_data"] == "2020-04" and "April 2020" in meta["warnings"][0]
    row, = data["results"]
    assert row["discretionary_excess_nzd_per_kg"] == "7.00" and row["premium_economy_checked_kg"] == 15
    assert "ONLY" in row["seat_only"] and "free" in row["free_infants"]
    first = check(page, 0, "bags", "NORTH SHORE")["results"][0]
    assert first["published_threshold"] == "10kg and over" and first["carry_on_kg"] == 5
    assert check(page, 0, "equipment", "bike")["results"][0]["one_way_nzd_per_item"] == "25"
    assert check(page, 0, "equipment")["results"][0]["terms"][1].endswith("5 ft")
    for before, after in (("2020", "2999"),
                          ("15kg and over", "17kg and over"), ("Kaitaia", "Auckland"),
                          ("5 kg", "8 kg"), ("ONLY", "LIMIT"), ("free of charge", "")):
        assert before in page
        check(page.replace(before, after, 1), 6, "bags", "Kerikeri")
    for before, after in (("10kg", "30kg"), ("$3.25", "$3..25"), ("NZ$3.25", "<del>NZ$3.25</del>"), ("NZ$3.25", "")):
        bad = page.replace(before, after, 1)
        check(bad, 6, "bags", "North Shore")
        partial = check(bad, 0, "bags")
        assert partial["results"] == [row] and partial["meta"]["skipped_count"] == 1
        assert "North Shore" in partial["meta"]["skipped"][0]["name"]
    assert check(page, 0, "bags", "“Nōrth–Shore”")["results"] == [first]
    check((page.encode(), "", cli.ROOT), 6, "bags")
    check((page.encode(), "", cli.URL + "?other"), 6, "equipment")
    check("<!--" + page + "-->", 6, "bags")
    check("<template>" + page + "</template>", 6, "equipment")
    data = check(page, 0, "equipment", "“fīshing—rods”")
    rod, = data["results"]
    assert rod["item"] == "fishing rod" and rod["one_way_nzd_per_item"] is None
    assert "3 metres" in rod["terms"][1] and "hooks" in rod["terms"][2]
    assert "unknown" in data["meta"]["warnings"][-1]
    assert check(page, 0, "equipment", "bikes")["results"][0]["item"] == "bike"
    assert check(page, 0, "equipment", "surfboards")["results"][0]["item"] == "surfboard"
    withdrawn = page.replace("NZ$25", "<s>NZ$25</s>")
    check(withdrawn, 6, "equipment", "bike")
    assert len(check(withdrawn, 0, "equipment")["results"]) == 2
    # A missing section must not change the identity or price of a different item.
    headings = ["<p><strong>" + h for h in ("SURFBOARDS", "BIKES", "FISHING RODS")] + ["<h5>10."]
    full = check(page, 0, "equipment")["results"]
    for i, record in enumerate(full):
        missing = page[:page.index(headings[i])] + page[page.index(headings[i + 1]):]
        partial = check(missing, 0, "equipment")
        assert partial["results"] == full[:i] + full[i + 1:]
        assert partial["meta"]["skipped"][0]["name"] == record["item"]
        check(missing, 6, "equipment", record["item"])
    check(page.replace("Space available, no guarantee", "NZ&#36;20, no guarantee"), 6, "equipment", "fishing rod")
    for before, item in (("Maximum surfboard length", "surfboard"), ("no changes on day", "surfboard"),
                         ("$25", "bike"), ("No e-bikes", "bike"), ("both wheels removed", "bike"),
                         ("remove fish hooks", "fishing rod"), ("3 metres", "fishing rod")):
        bad = page.replace(before, "", 1)
        check(bad, 6, "equipment", item)
        partial = check(bad, 0, "equipment")
        assert len(partial["results"]) == 2 and partial["meta"]["partial"]
        assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["listed"] == 3
        assert partial["meta"]["skipped"][0]["name"] == item
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "", cli.URL)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["equipment", "fishing rod"]) == 0
    assert "one_way_nzd_per_item: unknown" in out.getvalue()
    for bad in ("", page[:-10], page + page, page.replace("</html>", '<a rel="next">Next</a></html>')):
        check(bad, 6, "bags")
    check(cli.nzfetch.Blocked("403"), 4, "equipment")
    check(cli.nzfetch.FetchError("timeout"), 5, "bags")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, 4, "bags")["error"]["retry_after"] == "120"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["weights","bands","equipment","outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
