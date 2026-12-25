#!/usr/bin/env python3
"""Check household distinctions and deadlines without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGES = {p.stem: p.read_text() for p in (ROOT / "tests/fixtures").glob("*.html")}
FAMILY = PAGES["family-energy"]


def run(code, program="family", data=FAMILY, now=date(2026, 12, 23), error=None):
    out = io.StringIO()
    with patch.object(cli, "today", return_value=now), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", return_value=data, side_effect=error) as fetch:
        actual = cli.main([program, "--json"])
    assert actual == code, out.getvalue()[:300]
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
    else:
        assert payload["meta"]["source_url"] == fetch.call_args.args[0]
    return payload


def fixtures():
    out = run(0)
    assert out["meta"]["latest_data"] == "2026-09-22"
    family, = out["results"]
    assert all(value in family["amount_text"] for value in ("up to $180", "up to $198", "$20", "$22"))
    assert "15 June 2027" in family["application_text"]
    medical, = run(0, "medical", PAGES["medical-energy"])["results"]
    assert "Card / Veteran Gold Card • meet" in medical["who_can_apply"]
    life, = run(0, "life-support", PAGES["life-support"])["results"]
    assert "equipment type" in life["amount_text"] and "$" not in life["amount_text"]
    senior, = run(0, "seniors", PAGES["seniors-energy"])["results"]
    assert "cannot receive" in senior["who_can_apply"]
    run(6, "seniors", PAGES["seniors-energy"].replace("cannot receive", "can receive"))
    run(6, "gas")
    run(2, "unknown")
    run(6, now=date(2027, 6, 16))
    run(6, now=date(2026, 1, 1))
    old = run(0, data=FAMILY.replace("September 22, 2026", "September 22, 2024"))
    assert "366 days old" in old["meta"]["note"]
    for bad in ("", FAMILY[:-12], FAMILY.replace("198", "x"),
                FAMILY.replace("Who can apply", "New"), FAMILY.replace("Embedded network", "Retail"),
                FAMILY.replace("$22", ""), FAMILY.replace("</li>", "", 1), '<a rel="next">' + FAMILY,
                FAMILY.replace("</html>", '<a aria-label="Next page" href="?page=2">&gt;</a></html>')):
        run(6, data=bad)
    run(4, error=cli.nzfetch.Blocked("blocked"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, error=limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture payment differences, dates and errors")
