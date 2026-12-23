#!/usr/bin/env python3
"""Verify the finder labels, breaks, prices and source failures offline."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = """<html>
<div class="notice" role="note">
<div class="wrap"><b>Closed</b> for summer. <button id="news-open">Details</button></div>
</div>
<script>var FAST = 'https://foodtogether-site.white-disk-c45b.workers.dev';
viaFast('/hubs'); "GST included"</script></html>"""


class FixedDate(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 24, tzinfo=timezone.utc)


@patch.object(cli, "datetime", FixedDate)
def check_fixtures():
    data = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())

    def run(place="0626", code=0, source=data, page=PAGE):
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
                patch.object(cli.nzfetch, "fetch_json", side_effect=[source]), redirect_stdout(out):
            actual = cli.main([place, "--json"])
        result = json.loads(out.getvalue())
        meta = result["meta"]
        assert actual == code, result
        assert meta["retrieved_at"].endswith("Z") and meta["publisher"] and meta["source_url"] == cli.FEED
        if code:
            assert not result["results"] and result["error"]["code"] == code
            return result["error"]
        assert meta["latest_data"] == source["updated"] and meta["paging_complete"]
        assert meta["total"] == len(result["results"]) == 1 and meta["scanned"] == 2
        assert meta["site_notice"] == "Closed for summer." and meta["gst"] == "included"
        return meta, result["results"][0]

    meta, row = run()
    assert not meta["stale"] and row["postcode"] == "0626" and row["back"] == "Friday 12 February"
    assert row["directory_label"] == "On a break" and row["boxes"][0]["price_nzd"] == 20
    _, other = run("NGARUAWAHIA")
    assert other["postcode"] is None and other["directory_label"] == "By invitation"
    assert other["through_coordinator"] and other["order_by"] == "Wednesday"
    assert run(source=dict(data, updated="2026-11-18T12:00:00Z"))[0]["stale"]
    partial = deepcopy(data)
    partial["hubs"][0].update(boxes=[], pickup="")
    _, empty = run(source=partial)
    assert empty["boxes"] is None and empty["pickup"] is None
    run("626", 2)
    run("missing", 2)
    run("", 2)
    run(code=6, page=PAGE.replace("GST included", "plus GST"))
    run(code=6, page=PAGE.replace("news-open", "different"))
    for source in (dict(data, updated="2030-01-01T00:00:00Z"), dict(data, next="2"), {},
                   dict(data, hubs=[]), dict(data, hubs=data["hubs"] * 2), dict(data, markets=[])):
        run(code=6, source=source)
    for change in ({"invite": "yes"}, {"status": "other"}, {"back": ""}, {"boxes": [{"price": None}]},
                   {"boxes": [{"price": True}]}, {"postcode": 626}):
        bad = deepcopy(data)
        bad["hubs"][0].update(change)
        run(code=6, source=bad)
    run(code=4, page=cli.nzfetch.Blocked("challenge"))
    run(code=5, source=cli.nzfetch.FetchError("timeout"))
    limit = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert run(code=4, source=limit)["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("pickup_hubs")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
