#!/usr/bin/env python3
"""Offline NPWS feed and CLI failure checks."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, TODAY, check_fixture
from contract_test import audit_skill

PAGE = f'data-alerts-url="https://{cli.HOST}/api/v1/AlertsClosures/alerts/{"a"*36}"'


class Clock(cli.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls.combine(TODAY, cls.min.time(), tzinfo=tz)


def invoke(*args, expected=0, feed=SAMPLE, page=PAGE, failure=None):
    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_text", return_value=page), \
            patch.object(cli.nzfetch, "fetch_json", return_value=feed, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    meta = invoke("--limit", "1")["meta"]
    assert meta["total_matches"] == 2 and meta["truncated"] and meta["paging_complete"]
    match = invoke("--place", "gulf bend", "--kind", "closure")
    assert len(match["results"]) == 1 and "estimated" in match["results"][0]["AlertTimeText"]
    for args in [("--place", "Unknown"), ("--kind", " "), ("--kind", "Unknown"), ("--limit", "0")]:
        invoke(*args, expected=2)
    for feed in [{}, SAMPLE | {"next": "page2"}, SAMPLE | {"Alerts": []},
                 SAMPLE | {"Alerts": SAMPLE["Alerts"][:1]}, SAMPLE | {"Alerts": SAMPLE["Alerts"][:1]*2}]:
        invoke(expected=6, feed=feed)
    broken = deepcopy(SAMPLE)
    for row in broken["Alerts"]:
        row["LastModifiedDate"] = "2024-01-01T10:00:00"
    invoke(expected=6, feed=broken)
    broken = deepcopy(SAMPLE)
    del broken["Alerts"][0]["LocationDetail"]
    invoke(expected=6, feed=broken)
    invoke(expected=6, page=PAGE.replace(cli.HOST, "example.invalid"))
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


if __name__ == "__main__":
    main()
