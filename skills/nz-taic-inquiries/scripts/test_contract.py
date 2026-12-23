#!/usr/bin/env python3
"""Exercise real TAIC page excerpts offline."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
SEARCH = (FIXTURES / "search.html").read_text(encoding="utf-8")
DETAIL = (FIXTURES / "inquiry.html").read_text(encoding="utf-8")
QUERY = ["search", "Manahau", "--json"]
GET = ["get", "MO-2024-205", "--json"]


def offline(args, body):
    with patch.object(cli.nzfetch, "fetch_text", return_value=body):
        return cli.run(args)


def fixtures():
    page = offline(QUERY, SEARCH)
    assert page["meta"]["total"] == 3 and page["meta"]["paging_finished"]
    assert page["meta"]["retrieved_at"].endswith("Z")
    first = page["results"][0]
    assert first["number"] == "MO-2024-205" and first["incident_date"] == "2024-08-31"
    assert first["status"] == "In progress" and first["published_date"] == "2026-12-18"
    row = offline(GET, DETAIL)["results"][0]
    assert first.items() <= row.items()
    assert row["jurisdiction"] == "New Zealand"
    assert row["reports"][0]["url"].endswith("MO-2024-205%20Final%20Report.pdf")


def hostile():
    page2 = SEARCH.replace("1-3", "13-15").replace("of <strong>3", "of <strong>15")
    assert offline([*QUERY, "--page", "2"], page2)["meta"]["first"] == 13
    for args, body in (
        (QUERY, "</html>"), (QUERY, SEARCH[:-10]), (QUERY, page2),
        (QUERY, SEARCH.replace("card__pill", "different", 1)),
        (QUERY, SEARCH.replace("31 Aug 2024", "31 Feb 2024")),
        (QUERY, SEARCH.replace("of <strong>3", "of <strong>5")),
        (QUERY, SEARCH.replace('value="Manahau"', 'value=""')),
        ([*QUERY, "--mode", "rail"], SEARCH),
        (GET, DETAIL.replace(".pdf", ".exe")),
        (GET, DETAIL.replace("MO-2024-205", "RO-2024-205")),
    ):
        result = offline(args, body)
        assert not result["results"] and result["error"]["code"] == 6
    for args in (["search", "--mode", "road"], ["search", "--page", "0"], ["get", "../"]):
        assert offline(args, "")["error"]["code"] == 2
    for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            result = cli.run(QUERY)
            assert result["error"]["code"] == code and not result["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert result["error"]["retry_after"] == "30"


if __name__ == "__main__":
    audit = audit_skill(SKILL)
    fixtures()
    hostile()
    print(json.dumps(audit))
    raise SystemExit(0 if audit["ok"] else 1)
