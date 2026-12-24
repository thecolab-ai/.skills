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
    expired = [dict(SAMPLE[0], registration_expiry_date="2026-06-30T00:00:00.000"), *SAMPLE[1:]]
    assert "Past expiry" in invoke("--number", SAMPLE[0]["reg_no"], sample=expired)["meta"]["notice"]
    from datetime import timedelta
    with patch(__name__ + ".NOW", NOW + timedelta(days=371)):
        assert "days old" in invoke("--name", "cat vet")["meta"]["notice"]
    from cli import plain
    assert plain("Hawke’s Bay 2026–27") == plain("Hawkes Bay 2026-27")
    assert plain("Türkiye") == plain("Turkiye") and not plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    result = invoke("--suburb", "belconnen")
    assert result["meta"]["matched"] == 2 and result["meta"]["register_total"] == 3
    assert result["meta"]["paging_complete"] and result["meta"]["latest_data"] == "2026-09-18T06:12:31Z"
    assert invoke("--name", "cat vet")["results"][0]["reg_no"] == "VP008"
    assert invoke("--number", "vp069")["results"][0]["radiation_licence"] is None
    repeated = [{**r, "reg_no": "VP058"} if r["reg_no"] != "VP069" else r for r in SAMPLE]
    rows = invoke("--number", "vp058", sample=repeated)["results"]
    assert len(rows) == 2 and all(r["rows_with_number"] == 2 for r in rows)
    assert all("registration_holder_name" not in row for row in rows)
    assert "registration_holder_name" not in cli.URL
    modified = [{**SAMPLE[0], "conditions": "Yes\nReferral only", "premise_address": None}, *SAMPLE[1:]]
    adjusted = [{**col, "cachedContents": {"non_null": "2"}} if col["fieldName"] == "premise_address" else col
                for col in VIEW["columns"]]
    record = invoke("--number", SAMPLE[0]["reg_no"], sample=modified, view={**VIEW, "columns": adjusted})["results"][0]
    assert record["conditions"] == "Yes\nReferral only" and record["premise_address"] is None
    for args in ([], ["--name", ""], ["--number", "foo"], ["--suburb", "unknown"], ["--name", "nowhere"]):
        invoke(*args, expected=2)
    for data in ([], SAMPLE[:-1], SAMPLE + SAMPLE, [SAMPLE[1], *SAMPLE[1:]], {"next": 2}):
        invoke("--name", "vet", sample=data, expected=6)
    for key, bad in [("suburb", None), ("conditions", []), (":id", ""), ("premise_address", None),
                     (":updated_at", "2026-12-22T14:30:38Z")]:
        invoke("--name", "vet", sample=[{**SAMPLE[0], key: bad}, *SAMPLE[1:]], expected=6)
    for changes in ({"columns": []}, {"id": "other"}, {"rowsUpdatedAt": 1}, {"license": {}}):
        invoke("--name", "vet", view={**VIEW, **changes}, expected=6)
    invoke("--name", "vet", view=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("--name", "vet", sample=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke("--name", "vet", sample=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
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
    from contract_test import assert_empty_text
    with patch.object(cli, "fetch", side_effect=[view, rows]), patch.object(cli.time, "sleep"):
        assert_empty_text(cli.main, ['--suburb', 'Belconnen'], "No premises listed")
    contradiction = deepcopy(view)
    contradiction["columns"][0]["cachedContents"]["null"] = "1"
    invoke(*['--suburb', 'Belconnen'], view=contradiction, sample=[], expected=6)
    with patch.object(cli, "fetch", side_effect=[view, rows]), patch.object(cli.time, "sleep"), redirect_stdout(io.StringIO()) as out:
        assert cli.main(['--suburb', 'Belconnen', '--json']) == 0
    data = json.loads(out.getvalue())
    assert data["results"] == [] and data["meta"]["latest_data"]
    assert "No premises listed. Current registration and availability are unknown." in data["meta"]["notice"]

if __name__ == "__main__":
    check_empty_source()
    raise SystemExit(main())
