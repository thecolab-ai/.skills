#!/usr/bin/env python3
"""Offline register lookup, coverage and failure tests."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, SAMPLE, VIEW, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, sample=SAMPLE, view=VIEW, expected=0):
    with patch.object(cli, "datetime", Clock), patch.object(cli.time, "sleep"), patch.object(
            cli.nzfetch, "fetch_json", side_effect=[view, sample]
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
    from datetime import timedelta
    with patch(__name__ + ".NOW", NOW + timedelta(days=371)):
        assert "days old" in invoke("--place", "Stráthnairn")["meta"]["notice"]
    from cli import plain
    assert plain("Hawke’s Bay 2026–27") == plain("Hawkes Bay 2026-27")
    assert plain("Türkiye") == plain("Turkiye") and not plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    first, *rest = VIEW["columns"]
    invalid = dict(first, cachedContents=dict(first["cachedContents"], null=False))
    invoke("--place", "kingston", view=dict(VIEW, columns=[invalid, *rest]), expected=6)
    result = invoke("--place", "strathnairn")
    assert result["meta"]["matched"] == 1 and result["meta"]["register_total"] == 4
    assert result["meta"]["paging_complete"] and result["meta"]["latest_data"] == "2026-06-03T03:31:21Z"
    assert result["results"][0]["matched_fields"] == ["division_current"]
    assert invoke("--id", "7408")["results"][0]["block_notified"] == "1632"
    assert len(invoke("--place", "kingston")["results"]) == 2
    assert len(invoke("--place", "Belconnen")["results"]) == 2
    missing = [{k: v for k, v in row.items() if k != "id" or row["id"] != "7408"} for row in SAMPLE]
    view = {**VIEW, "columns": [{"fieldName": "id", "cachedContents": {"non_null": "3"}}, *VIEW["columns"][1:]]}
    assert invoke("--place", "Strathnairn", view=view, sample=missing)["results"][0]["id"] is None
    for args in ([], ["--place", " "], ["--place", "-"], ["--place", "unknown"], ["--id", "1234"]):
        invoke(*args, expected=2)
    for data in ([], SAMPLE[:-1], SAMPLE + SAMPLE, [SAMPLE[1], *SAMPLE[1:]], {"next": 2}, missing):
        invoke("--place", "Kingston", sample=data, expected=6)
    for key, bad in [("district_notified", None), ("site_description", []), (":id", ""),
                     (":updated_at", "2026-12-22T14:30:38Z"), ("block_notified", "")]:
        invoke("--id", "7408", sample=[{**SAMPLE[0], key: bad}, *SAMPLE[1:]], expected=6)
    for changes in ({"columns": []}, {"id": "other"}, {"rowsUpdatedAt": 1}, {"license": {}}):
        invoke("--id", "7408", view={**VIEW, **changes}, expected=6)
    invoke("--id", "7408", view=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("--id", "7408", sample=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke("--id", "7408", sample=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, VIEW

def check_empty_source():
    rows = SAMPLE[:0]
    view = deepcopy(VIEW)
    for column in view["columns"]:
        column["cachedContents"].update(non_null="0", null="0")
    # The portal has answered like this, with zero counts, under the date of the full register.
    invoke("--place", "Kingston", view=view, sample=rows, expected=6)

if __name__ == "__main__":
    check_empty_source()
    raise SystemExit(main())
