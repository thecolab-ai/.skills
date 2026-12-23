#!/usr/bin/env python3
"""Offline gallery calendar checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
LIST = (FIXTURES / "list.html").read_text(encoding="utf-8")
EVENT = (FIXTURES / "event.html").read_text(encoding="utf-8")


def invoke(code, source, *args):
    with patch.object(cli, "datetime") as clock, patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        clock.now.return_value = datetime(2026, 12, 23, 12, tzinfo=cli.NZ)
        if isinstance(source, Exception):
            fetch.side_effect = source
        else:
            fetch.side_effect = lambda url, **kw: (source.encode(), "text/html", url)
        with redirect_stdout(io.StringIO()) as out:
            result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, LIST, "list")
    assert data["meta"]["gallery_notice"] == "Closed Christmas Day."
    assert data["results"][0]["when"] == "Daily 11am and 2pm"
    data = invoke(0, EVENT, "show", "bird-cyanotypes")
    event, = data["results"]
    assert len(event["session_options"]) == 2 and "15 January" in event["session_options"][1]
    assert event["schedule_and_venue"][-1] == "$5 per person"


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    for old, new in (("2026", "2024"), ("date-wrap", "time"), ("</body>", ""),
                     ("All events", "Today"), ("item-listing", "listing")):
        invoke(6, LIST.replace(old, new), "list")
    invoke(6, EVENT.replace('value="2"', 'value="?"'), "show", "bird-cyanotypes")
    start, body = LIST.split("<h3>All events</h3>")
    cards = body.split("</main>")[0]
    many = start + "<h3>All events</h3>" + "".join(cards.replace("daily-guided-tours", f"tour-{n}") for n in range(12))
    link = '<a href="/exhibitions/?section=events&amp;p=3" class="next-page">Load more</a>'
    page = many.replace("type-event", "type-event is-featured", 1) + link + "</main></body>"
    meta = invoke(0, page, "list", "--page", "2")["meta"]
    assert meta["next_page"] == 3 and not meta["complete"] and meta["total"] is None
    invoke(6, page, "list")
    invoke(6, page.replace(link, ""), "list")
    invoke(2, "", "show", "../invalid")
    invoke(2, "", "list", "--page", "0")
    invoke(2, cli.nzfetch.FetchError("HTTP 404"), "show", "no-such-event")
    invoke(4, cli.nzfetch.Blocked("403"), "list")
    invoke(5, cli.nzfetch.FetchError("timeout"), "list")
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="90"), "list")
    assert limited["error"]["retry_after"] == "90"
    print("[PASS] calendar dates, closure, sessions, pagination, missing fields and outages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
