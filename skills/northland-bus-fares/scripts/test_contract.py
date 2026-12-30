#!/usr/bin/env python3
"""Test regional tables, city fares, concessions and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(pages, expected, *args):
    with patch.object(cli, "fetch_text", side_effect=pages) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z") and fetch.call_count == len(pages)
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        return data


def checks():
    route, matrix, city = fixture()
    url = cli.FARES
    alternate = url + "/"
    for final, expected in ((alternate, 0), (url.rstrip("/") + "/other", 6)):
        reply = (city.encode(), "text/html", final)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
            result = cli.lookup(["citylink"])
        assert result.get("error", {}).get("code", 0) == expected, result

    check([], 2, "unknown")
    check([], 2, "citylink", "--row", "  ")
    check([route], 2, "hikurangi", "--row", "missing")
    assert check([city], 0, "citylink", "--row", "infants")["results"][0]["fares"]["Fare"] == "FREE"
    result = check([matrix], 0, "mid-north-2", "--row", "A")
    assert result["meta"]["total"] == 1 and result["meta"]["listed"] == 4
    assert result["meta"]["latest_data"] is None and result["meta"]["paging_complete"]
    assert result["results"][0]["fares"] == {"A": None, "B": "$1.00", "C": "$2.00", "D": None}
    assert check([route], 0, "hikurangi")["meta"]["payment"] == "CASH ONLY"
    variant = route.replace("&#x101;", "a").replace("off-peak", "off‑peak")
    assert check([variant], 0, "hikurangi")["results"][0]["fares"]["ONE WAY"] == "$1.25"
    check(["<!--" + route], 6, "hikurangi")
    check([route.replace("</html>", '<a href="/fares?sort=name&amp;page=2">2</a></html>')], 6, "hikurangi")
    check([route.replace("$1.25", "<del>$1.25</del>")], 6, "hikurangi")
    for bad in ("", route[:-25], route.replace("ONE WAY", "RETURN"), route.replace("$1.25", ""),
                route.replace("off-peak", ""), route.replace("CASH ONLY", "Card"), route + route,
                route.replace("</html>", '<a rel = "alternate next">Next</a></html>')):
        check([bad], 6, "hikurangi")
    for bad in (matrix.replace("<td>A", "<td>B"), matrix.replace("<table>", "<table hidden>"),
                matrix.replace("<td>D</td>", "", 1), matrix.replace("&nbsp;", "$1", 1),
                "<!--" + matrix + "-->"):
        check([bad], 6, "mid-north-2")
    for damaged in (matrix.replace("$2.00", "TBC", 1), matrix.replace("$2.00", "<s>$2.00</s>", 1),
                    matrix.replace("<td>$2.00</td>", "", 1), matrix.replace("<tr><td>A", "<tr hidden><td>A")):
        partial = check([damaged], 0, "mid-north-2")
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"] == ["A"]
        assert meta["listed"] == 4 and meta["total"] == 3 and "Skipped 1" in meta["warnings"][-1]
        assert [r["label"] for r in partial["results"]] == ["B", "C", "D"]
        assert check([damaged], 6, "mid-north-2", "--row", "A")["meta"]["skipped"] == ["A"]
        assert check([damaged], 0, "mid-north-2", "--row", "B")["meta"]["partial"]
    dashed = matrix.replace("$2.00", "—", 1)
    assert check([dashed], 0, "mid-north-2")["results"][0]["fares"]["C"] is None
    check([city.replace("5-18", "6-15")], 6, "citylink")
    for bad in ("<strike>$1.00</strike>", "TBC", "$1.00 $2.00", "", '<span hidden>$1.00</span>'):
        partial = check([city.replace("$1.00", bad)], 0, "citylink")
        assert partial["meta"]["skipped"] == ["Adults"] and len(partial["results"]) == 2
    assert check([city.replace("5-18", "5–18")], 0, "citylink", "--row", "5-18")["meta"]["total"] == 1
    check([city.replace("<ul>", "<ul hidden>")], 6, "citylink")
    check([city.replace("<p>Test cash", "<p hidden>Test cash")], 6, "citylink")
    check([city.replace("Test off-peak", "<del>Test off-peak</del>")], 6, "citylink")
    check([route.replace("<p>Example off-peak", "<p hidden>Example off-peak")], 6, "hikurangi")
    check([matrix.replace("<td>$1.00", "<td colspan = '2'>$1.00", 1)], 6, "mid-north-2")
    ahipara = route.replace(cli.ROUTES["hikurangi"][1].replace("ā", "&#x101;"), cli.ROUTES["ahipara"][1])
    ahipara = ahipara.replace("<td><strong>ONE WAY</strong></td>", "<td>SINGLE</td><td>STUDENT</td><td></td>")
    ahipara = ahipara.replace("<tr><td>Test/Example</td><td>$1.25</td></tr>",
                              "<tr><td>A</td><td>$1.25</td><td>-</td><td></td></tr>"
                              "<tr><td>B</td><td>$2.00</td><td>-</td><td>?</td></tr>"
                              "<tr><td>C</td><td>$3.00</td><td>-</td><td></td></tr>")
    assert check([ahipara], 0, "ahipara")["meta"]["skipped"] == ["B"]
    check([city.replace("FREE", "")], 6, "citylink")
    check([cli.nzfetch.Blocked("403")], 4, "ahipara")
    check([cli.nzfetch.FetchError("timeout")], 5, "citylink")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check([limited], 4, "pukenui")["error"]["retry_after"] == "120"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["fare matrices", "concessions", "pagination", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
