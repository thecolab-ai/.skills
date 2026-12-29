#!/usr/bin/env python3
"""Check city and date selection, partial guides and network failures."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixture


def invoke(code=0, city="Sydney", day="2026-12-24", feed=SAMPLE, error=None, final=None):
    def fetch(url, **kwargs):
        if error:
            raise error
        return json.dumps(feed).encode(), "application/json", final or url

    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(out):
        assert cli.main([city, "--date", day, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    assert invoke(city="SYDNEY")["meta"]["returned"] == 3
    for city in ("  “Sȳdney”  ", "Syd’ney", "—Sydney–"):
        meta = invoke(city=city)["meta"]
        assert meta["city"] == "Sydney" and meta["service"] == "LOCAL_SYDNEY"
    invoke(2, "Sydney–Perth")
    invoke(2, "cairns")
    invoke(2, day="2026-02-29")
    invoke(6, "Canberra")
    invoke(6, day="2026-12-23")
    invoke(6, feed={})
    invoke(6, feed=dict(SAMPLE, next="page2"))
    invoke(6, feed=dict(SAMPLE, formattedScheduleArray=SAMPLE["formattedScheduleArray"][:3]))
    for key, value in (("start", "5:31am"), ("title", ""), ("presenters", [None]), ("stationsInfo", []),
                       ("rawEndTime", "2026-12-24T07:30:00"), ("url", "https://example.org/")):
        feed = deepcopy(SAMPLE)
        feed["formattedScheduleArray"][1]["items"][0][key] = value
        m = invoke(feed=feed)["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["returned"] == 2 and m["gaps"]
    feed = deepcopy(SAMPLE)
    feed["formattedScheduleArray"][0]["items"][0]["rawEndTime"] = "2026-12-24T18:30:00+00:00"
    m = invoke(feed=feed)["meta"]
    assert m["partial"] and m["returned"] == 2 and m["skipped_count"] == 1
    assert "Early item 1" in m["skipped"][0]
    # One local day across Sydney's autumn clock change is 25 elapsed hours.
    slot = dict(SAMPLE["formattedScheduleArray"][0]["items"][0], start="2:00am", end="2:00am",
                rawStartTime="2026-04-04T15:00:00Z", rawEndTime="2026-04-05T16:00:00Z")
    cli.programme(slot, "LOCAL_SYDNEY", cli.ZoneInfo("Australia/Sydney"), cli.datetime(2026, 4, 5).date())
    feed = deepcopy(SAMPLE)
    items = feed["formattedScheduleArray"][1]["items"]
    items.append(deepcopy(items[0]))
    assert invoke(feed=feed)["meta"]["skipped_count"] == 2
    for city, expected in (("Darwin", "00:30"), ("Perth", "23:00"), ("Adelaide", "01:30")):
        zone = cli.ZoneInfo("Australia/" + city)
        t = cli.datetime.fromisoformat("2026-12-23T15:00:00+00:00")
        assert t.astimezone(zone).strftime("%H:%M") == expected
    invoke(4, error=cli.nzfetch.Blocked("challenge"))
    assert invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="8"))["error"]["retry_after"] == "8"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


def check_empty():
    raw = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_bytes()
    day = "2031-02-11"
    url = cli.BASE + "/core-next/api/schedule?service=LOCAL_SYDNEY&date=" + day + "&tz=Australia%2FSydney&ratio=1x1"
    for flags in (["--json"], []):
        args = ["Sydney", "--date", day] + flags
        out = io.StringIO()
        with (patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "application/json", url)),
              redirect_stdout(out)):
            assert cli.main(args) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No programmes listed" in text
    reply = json.loads(raw)
    invoke(6, feed=reply, day=day, final=url.replace("&date=" + day, ""))
    invoke(6, feed=reply, day=day, final=url.replace("LOCAL_SYDNEY", "LOCAL_PERTH"))
    invoke(6, feed=dict(reply, error="maintenance"), day=day)
    invoke(6, feed=reply, city="Perth", day=day)
    feed = deepcopy(SAMPLE)
    for block in feed["formattedScheduleArray"]:
        block["items"] = []
    assert "No programmes listed" in invoke(feed=feed)["meta"]["notice"]
    bad = deepcopy(feed)
    bad["formattedScheduleArray"][0]["error"] = "down"
    invoke(6, feed=bad)
    del feed["formattedScheduleArray"][0]["items"]
    invoke(6, feed=feed)


if __name__ == "__main__":
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
