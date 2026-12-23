#!/usr/bin/env python3
"""Offline checks for published Canberra waiting time records."""
from contextlib import redirect_stdout
from datetime import datetime, timedelta
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, NOW, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, page=SAMPLE, failure=None, expected=0):
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_text", return_value=page, side_effect=failure
    ), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    payload = json.loads(out.getvalue())
    assert code == expected, payload
    meta = payload["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"] == cli.URL and meta["publisher"]
    if expected:
        assert payload["error"]["code"] == expected and not payload["results"]
    return payload


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    ed = invoke("--service", "ed")
    assert ed["meta"]["matched"] == 2 and ed["meta"]["latest_data"].endswith("21:42:00.000+11:00")
    assert invoke("--name", "dickson")["results"][0]["patients_waiting"] == 2
    for args in (["--service", "hospital"], ["--name", " "], ["--name", "xyz"],
                 ["--name", "Belconnen", "--service", "ED"]):
        invoke(*args, expected=2)
    for old, new in [('r1c2">No</td>', 'r1c2">Yes</td>'), ("21:42:00", "22:42:00"),
                     ('"queue":"1"', '"queue":"-1"'), ('"Wait"', '"Unknown"'),
                     ('"0:55"', '"0:70"'), ('"BELWIC"', '"GUNWIC"'),
                     ('id="divAlertsJSON">', 'id="divAlertsJSON">[{}]'),
                     ('id="tblEntities"', 'id="missing"')]:
        assert old in SAMPLE
        invoke(page=SAMPLE.replace(old, new, 1), expected=6)
    invoke(page="", expected=6)
    invoke(page=SAMPLE[:-400], expected=6)
    old = invoke("--service", "ED", page=SAMPLE.replace("21:42:00", "20:42:00"))
    assert old["meta"]["partial"] and "latest_data" not in old["meta"]
    assert all(r["reading_state"] == "stale" and r["wait_h_mm"] is None for r in old["results"])
    null = invoke("--name", "Belconnen", page=SAMPLE.replace('"queue":"1"', '"queue":null', 1))
    assert null["results"][0]["patients_waiting"] is None and null["meta"]["partial"]
    # 22:00 in summer. The same UTC hour is 21:00 in winter.
    late = NOW + timedelta(minutes=15)
    closed = cli.parse(SAMPLE, late)
    assert all(r["reading_state"] == "outside published hours" and r["patients_waiting"] is None
               for r in closed if r["service"] == "WIC")
    winter = cli.parse(SAMPLE.replace("2026-12-23", "2026-06-23"),
                       datetime.fromisoformat("2026-06-23T11:00:00+00:00"))
    assert all(r["reading_state"] == "stale" for r in winter)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


if __name__ == "__main__":
    main()
