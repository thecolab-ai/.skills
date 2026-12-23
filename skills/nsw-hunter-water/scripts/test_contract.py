#!/usr/bin/env python3
"""Offline CLI and validation checks for Hunter Water."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, SAMPLE, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, sample=SAMPLE, failure=None, expected=0):
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_json", return_value=sample, side_effect=failure
    ), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    payload = json.loads(out.getvalue())
    assert code == expected, payload
    meta = payload["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"] == cli.URL
    assert cli.NOTICE in meta["licence"] and meta["publisher"]
    if expected:
        assert payload["error"]["code"] == expected and not payload["results"]
    return payload


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    meta = invoke()["meta"]
    assert meta["matched"] == meta["total_rows"] == 5 and meta["paging_complete"]
    assert meta["updated_local"] == "2026-06-05T18:00:00+10:00"
    assert meta["latest_data"] == SAMPLE["response"]["updated"]
    assert invoke("--name", "ANNA BAY")["results"][0]["source_type"] == "Sandbeds"
    assert invoke("--name", "total")["results"][0]["last_month"]["storage_ml"] == 208
    for name in ("", "Anna", "Sydney"):
        invoke("--name", name, expected=2)
    for stamp in ("2026-06-02T08:00:00Z", "2026-06-05T10:00:00Z", "2026-06-05T08:00:00", None):
        data = deepcopy(SAMPLE)
        data["response"]["updated"] = stamp
        invoke(sample=data, expected=6)
    for damage in (
        lambda body: body.update(next="2"),
        lambda body: body["reservoirs"].clear(),
        lambda body: body["reservoirs"].pop(),
        lambda body: body["reservoirs"][0].update(label="Chichester"),
        lambda body: body["total"].pop("levelAmount"),
        lambda body: body["total"]["capacityAmount"].update(lastYear=0),
        lambda body: body["total"]["levelPercent"].update(lastWeek=55),
        lambda body: body["total"].update(levelAmount=dict.fromkeys(body["total"]["levelAmount"], 0),
                                         levelPercent=dict.fromkeys(body["total"]["levelPercent"], 0)),
        lambda body: body["reservoirs"][0]["levelAmount"].update(current=False),
        lambda body: body["reservoirs"][0]["levelAmount"].update(current=float("nan")),
        lambda body: body["reservoirs"][0]["levelAmount"].update(current=None),
    ):
        data = deepcopy(SAMPLE)
        damage(data["response"])
        invoke("--name", "Tomago", sample=data, expected=6)
    invoke(sample={}, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


if __name__ == "__main__":
    raise SystemExit(main())
