#!/usr/bin/env python3
"""Offline CLI and parser checks for ACT household bins."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, PAGE, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, page=PAGE, failure=None, expected=0):
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_text", return_value=page, side_effect=failure
    ), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    payload = json.loads(out.getvalue())
    assert code == expected, payload
    meta = payload["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith(cli.URL)
    if expected:
        assert payload["error"]["code"] == expected and not payload["results"]
    return payload


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    info = invoke("Dunlop")["meta"]
    assert info["matched_zones"] == 2 and info["total_zones"] == 4 and info["paging_complete"]
    assert invoke("lyneham north")["results"][0]["zone"] == "Lyneham North"
    january = invoke("Dunlop", "--next-month", page=PAGE.replace("2026-12-", "2027-01-"))
    assert january["meta"]["source_url"].endswith("SQ_CALENDAR_DATE=2027-01-01")
    assert january["results"][0]["dates"][0]["day"] == "Friday"
    invoke("Dunlop", "--next-month", expected=6)
    for name in ("", "Dun", "Unknown"):
        invoke(name, expected=2)
    for old, new in [("12 December", "10 December"), ("10:11:12", "23:00:00"),
                     ("eventDate", "missing"), ("binicon-", "missing"), ("FOGO Bin", "Mixed"),
                     ('class="event"', 'class="other"'), ('class="date"', 'class="header"'),
                     ("2026-12-14", "2026-12-15"), ("calendar-pdf", "missing"),
                     ('value="Dunlop (south)"', 'value="Other"'), ("</div>", "<div>")]:
        assert old in PAGE
        invoke("Lyneham", page=PAGE.replace(old, new, 1), expected=6)
    invoke("Lyneham", page="", expected=6)
    invoke("Lyneham", page=PAGE[:-30], expected=6)
    invoke("Lyneham", failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("Lyneham", failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke("Lyneham", failure=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


if __name__ == "__main__":
    raise SystemExit(main())
