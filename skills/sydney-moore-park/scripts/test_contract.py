#!/usr/bin/env python3
"""Offline calendar integrity checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import CARD, PANEL, detail, fixture, page
from contract_test import audit_skill

OTHER = CARD.replace("example", "other").replace("Example", "Test").replace("Saturday, January 2", "Mon, Jan 4 - Wed, Jan 6")


class Fixed(datetime):
    @classmethod
    def now(cls, tz):
        return cls(2026, 12, 24, tzinfo=tz)


def check(*args, replies=None, expected=0):
    with patch.object(cli, "datetime", Fixed), patch.object(cli.nzfetch, "fetch_text", side_effect=replies or [page()]):
        with redirect_stdout(io.StringIO()) as out:
            actual = cli.main(["allianz", *args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == expected, data.get("error")
    assert data["meta"]["source_url"].startswith("https://www.allianzstadium.com.au/events")
    assert data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixture()
    hit = check("--name", "TEST", replies=[page(CARD + OTHER)])
    assert hit["meta"]["total"] == 2 and hit["meta"]["returned"] == 1
    assert hit["results"][0]["end_date"] == "2027-01-06"
    timing = PANEL + PANEL.replace("Gates Open", "First game").replace("4:30", "4:50")
    match = check("--details", replies=[page(), detail(timing + "<p>Date TBC</p>")])
    assert match["results"][0]["page_mentions_tbc"] and match["meta"]["detail_retrieved_at"]
    assert [r["time"] for r in match["results"][0]["timings"]] == ["4:30 PM", "4:50 PM"]
    member = '<div class="min-h-[60px] box"><div><p>Member Access</p></div></div>'
    assert check("--details", replies=[page(), detail(member)])["results"][0]["timings"] is None
    for bad in [detail(""), detail().replace("Example", "Another"), detail().replace("January", "May"),
                detail().replace("4:30", "4:67"), detail().replace("Gates Open", "<s>Gates Open</s>")]:
        check("--details", replies=[page(), bad], expected=6)
    for name in (" ", "absent"):
        check("--name", name, expected=2)
    check("--details", replies=[page(CARD + OTHER)], expected=2)
    for broken in [CARD.replace("4:50", "4:60"), CARD.replace("category", "changed"),
                   CARD.replace("Saturday", "Sunday"), CARD.replace("January 2", "January 32"),
                   CARD.replace("A-Leagues", "\ufffd"), CARD, CARD.replace("A-Leagues", "<span hidden>old</span>")]:
        meta = check(replies=[page(CARD + broken)])["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 1
        check("--name", "absent", replies=[page(CARD + broken)], expected=6)
    with patch.object(Fixed, "now", return_value=datetime(2028, 1, 1)):
        assert "Stale" in check()["meta"]["note"]
    for bad in ["", page(""), page()[:-10],
                page().replace("</html>", '<a rel="next">Next</a></html>'), page().replace("Allianz", "Other")]:
        check(replies=[bad], expected=6)
    with patch.object(cli, "ZoneInfo", side_effect=cli.ZoneInfoNotFoundError("missing")):
        check(expected=3)
    check(replies=[cli.nzfetch.Blocked("403")], expected=4)
    check("--details", replies=[page(), cli.nzfetch.FetchError("timeout")], expected=5)
    limited = check(replies=[cli.nzfetch.RateLimited("429", retry_after="35")], expected=4)
    assert limited["error"]["retry_after"] == "35"
    print(json.dumps(audit))
