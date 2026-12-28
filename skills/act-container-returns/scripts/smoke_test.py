#!/usr/bin/env python3
"""Check published holiday rows and live directory markers."""
from datetime import datetime, timezone
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def page(path, body):
    return (f'<html><link rel="canonical" href="{cli.URL}{path}" />'
            f'<main id="main" class="site-main">{body}</main></html>')


INDEX = page("", '<div id="all-return-points">' + SAMPLE["card"] + "</div>"
             + "<div id='full-return-points-map'>" + SAMPLE["marker"] + "</div>")
DETAIL = page("mitchell/", '<article id="post-474">' + SAMPLE["detail"]
              + '<div id="notes"><h3>Notes</h3><p>Sample notice.</p></div>'
              + '<h2>About this return point</h2><div class="feature">Bag, drop and go</div></article>')


def fixtures():
    points, issues = cli.directory(INDEX)
    assert len(points) == 1 and not issues
    key, row = points[0]
    assert row["address"] == "83 Grimwade St, Mitchell ACT 2911, Australia"
    result = cli.details(DETAIL, key, row, datetime.now(timezone.utc))
    assert result["notes"] == "Sample notice." and result["modified"] is None
    assert result["hours"][2] == {"days": "Christmas Day", "hours": "Closed"}


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture Mitchell hours and notices")
    doc = cli.lookup([])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    else:
        assert doc["results"], doc.get("error")
        m = doc["meta"]
        assert m["returned"] + m["skipped_count"] == m["total"]
        print("[PASS] live directory", m["returned"], m["skipped"])
