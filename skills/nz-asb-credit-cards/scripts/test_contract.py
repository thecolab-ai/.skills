#!/usr/bin/env python3
"""Check the card terms without network access."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/cards.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None):
    out = io.StringIO()
    with redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    meta = data["meta"]
    assert meta["latest_data"] is None and "freshness unknown" in meta["notice"]
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 4
    flex, light, rewards, platinum = data["results"]
    assert flex["cash_advance_pa"] == flex["purchase_pa"] == "8.88%" and flex["annual_card_fee_nzd"] == 0
    assert light["purchase_pa"] == "12.34%" and light["cash_advance_pa"] == "21.05%"
    assert rewards["annual_card_fee_nzd"] == 41 and platinum["annual_card_fee_nzd"] == 90
    assert "example purchases" in platinum["foreign_currency"]
    assert platinum["url"].endswith("/visa-platinum-rewards.html")
    for tag in ("del", "s", "strike", "span hidden", "span style='display: none'",
                "span aria-hidden='true'", "span style='text-decoration:line-through'"):
        page = PAGE.replace("12.34%", f"<{tag}>12.34%</{tag.split()[0]}>")
        part = invoke(page=page)
        assert part["results"] == [flex, rewards, platinum]
        assert part["meta"]["partial"] and light["card"] in part["meta"]["warning"]
    page = PAGE.replace("$90 annual card fee.", "<span hidden>$90 annual card fee.</span>")
    assert invoke(page=page)["results"] == [flex, light, rewards]
    invoke(page=PAGE.replace("<li>", "<li hidden>"), expected=6)
    invoke(page=PAGE.replace("<p>Interest rate", "<p hidden>Interest rate"), expected=6)
    invoke("--card", "unknown", expected=2)
    invoke("--page", "2", expected=2)
    for page in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("8.88%", "7.00%", 1),
                 PAGE.replace("No annual card fee", "Offer"), PAGE.replace("annual card fee.", "monthly fee."),
                 PAGE.replace("visa-light", "visa-lite"), PAGE.replace("No foreign currency", "No purchase"),
                 PAGE.replace("21.05%", "unknown"), PAGE.replace("excluding", "including"),
                 PAGE.replace("12.34%", ""), PAGE.replace("p.a.", "monthly"), PAGE.replace("$41", "$0"),
                 PAGE.replace("</ul>", "", 1), PAGE + '<a rel="next">Next</a>',
                 PAGE.replace("</html>", "<a class='next' href='?page=2'>More</a></html>")):
        invoke(page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
