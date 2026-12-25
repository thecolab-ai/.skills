#!/usr/bin/env python3
"""Verify list years and award distinctions offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
F = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
BODY = "".join(f"<h3>Storylines Notable {name} (label)</h3>" + F["widget"].format(F["card"])
               for name in cli.CATEGORIES.values())
PAGE = F["open"] + BODY + F["close"]
def invoke(code, response, *args):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.side_effect = lambda url, **kw: (response.encode(), "text/html", url)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, PAGE, "2025", "--category", "te-reo", "--query", "pukeko")
    row, = data["results"]
    assert row["title"] == "Peta Pūkeko" and row["category"] == "te-reo"
    assert row["award"] == "Notable" and row["credit_label"].endswith("(Example Press, 2024)")
    assert data["meta"]["latest_data"].startswith("2026") and data["meta"]["list_year"] == 2025
    assert data["meta"]["total"] == 5 and data["meta"]["paging_complete"]
    extra = F["widget"].format(F["special"])
    for entry, award in ((extra, "Highly Commended"),
                         (F["honour"] + extra.replace("<strong>Highly Commended:</strong>", ""), "Honour Book")):
        result = invoke(0, F["open"] + BODY + entry + F["close"], "2025", "--query", "Example Book")
        special, = result["results"]
        assert special["title"] == "Example Book" and special["award"] == award


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    invoke(2, PAGE, "2023")
    invoke(2, PAGE, "2025", "--query", "unknown")
    invoke(2, PAGE, "2025", "--category", "unknown")
    invoke(2, PAGE, "2025", "--page", "2")
    for bad in ("", PAGE[:-8], PAGE.replace("Notable Te Reo", "Unknown"), PAGE.replace("2025", "2024"),
                PAGE.replace("<h4>", "<h5>"), PAGE.replace('"dateModified"', '"updated"'),
                PAGE.replace(F["card"], "", 1), '<a rel="next">' + PAGE,
                "<a class='next' href='?start=9'>&gt;</a>" + PAGE):
        invoke(6, bad, "2025")
    invoke(4, cli.nzfetch.Blocked("403"), "2025")
    invoke(5, cli.nzfetch.FetchError("unavailable"), "2025")
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), "2025")
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] list year, awards, labels, broken and blocked pages")
    return 0


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    raise SystemExit(main())
