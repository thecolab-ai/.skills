#!/usr/bin/env python3
"""Offline directory lookup, coverage and failure tests."""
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
            cli, "fetch", side_effect=[view, sample]
    ), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    payload = json.loads(out.getvalue())
    assert code == expected, payload
    meta = payload["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"] == cli.URL and meta["publisher"]
    if expected:
        assert payload["error"]["code"] == expected and not payload["results"]
    return payload


def check_listings():
    # A bad address cannot explain two supplied operators when the snapshot has one.
    invoke("--name", "test", sample=[dict(SAMPLE[0], address="Mismatched"),
                                      dict(SAMPLE[1], operator="Other Group")], expected=6)
    for name, query in (("W. E. O'Brien Court", "W E O’Brien"), ("Sant' Antonio", "Sānt’Antonio")):
        result = invoke("--name", query, sample=[dict(SAMPLE[0], village_name=name), SAMPLE[1]])
        assert [r["village_name"] for r in result["results"]] == [name]
    invoke("--name", "...", expected=2)
    for bad in (None, {}, dict(SAMPLE[0], address="Mismatched"), dict(SAMPLE[0], website=[]),
                {**SAMPLE[0], ":updated_at": "bad date"}, dict(SAMPLE[0], phone_number=None)):
        data = [bad, SAMPLE[1]]
        result = invoke("--suburb", "Sample Hill", sample=data)
        assert [r["village_name"] for r in result["results"]] == ["Test Village"]
        meta = result["meta"]
        assert meta["directory_total"] == 2 and meta["missing_operators"] == 1
        assert meta["partial"] and meta["skipped_count"] == 1 and "row 1" in meta["skipped"][0]
        if bad:
            assert "Example Court" in meta["notice"]
        assert invoke("--name", "absent", sample=data, expected=6)["meta"]["skipped"] == meta["skipped"]
    columns = [dict(c, cachedContents={"non_null": "1", "null": "1"})
               if c["fieldName"] == "village_name" else c for c in VIEW["columns"]]
    result = invoke("--name", "test", sample=[dict(SAMPLE[0], village_name=None), SAMPLE[1]],
                    view=dict(VIEW, columns=columns))
    assert result["meta"]["skipped_count"] == 1
    invoke("--name", "test", sample=[dict(SAMPLE[0], operator=None), SAMPLE[1]], expected=6)
    three = dict(VIEW, columns=[dict(c, cachedContents={"non_null": "2" if c["fieldName"] == "operator" else "3",
                                                      "null": c["cachedContents"]["null"]}) for c in VIEW["columns"]])
    duplicate = [{**SAMPLE[0], ":id": "row  a"}, SAMPLE[1], {**SAMPLE[0], ":id": "row a"}]
    result = invoke("--suburb", "Sample Hill", view=three, sample=duplicate)
    assert result["meta"]["skipped_count"] == 2 and result["results"][0]["village_name"] == "Test Village"


def main():
    view = dict(VIEW, columns=[dict(c, cachedContents={"non_null": "0", "null": "0"}) for c in VIEW["columns"]])
    empty = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    data = invoke("--name", "court", sample=empty, view=view)
    assert data["results"] == [] and "No villages listed" in data["meta"]["notice"]
    numeric = dict(view, columns=[dict(c, cachedContents={"non_null": 0, "null": 0}) for c in VIEW["columns"]])
    assert invoke("--name", "court", sample=empty, view=numeric)["results"] == []
    invoke("--name", "court", sample=empty, expected=6)
    invoke("--name", "court", sample=empty, view=dict(view, next=2), expected=6)
    malformed = dict(view, columns=[dict(c, cachedContents={"non_null": False, "null": "0"}) for c in VIEW["columns"]])
    invoke("--name", "court", sample=empty, view=malformed, expected=6)
    from datetime import timedelta
    with patch(__name__ + ".NOW", NOW + timedelta(days=35)):
        assert "days old" in invoke("--name", "example court")["meta"]["notice"]
    from cli import plain
    assert plain("Hawke’s Bay 2026–27") == plain("Hawkes Bay 2026-27")
    assert plain("Türkiye") == plain("Turkiye") and not plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    result = invoke("--suburb", "  sample  hill ")
    assert result["meta"]["matched"] == 2 and result["meta"]["directory_total"] == 2
    assert result["meta"]["paging_complete"] and result["meta"]["latest_data"] == "2026-12-19T18:31:31Z"
    assert invoke("--name", "example court")["results"][0]["operator"] == "Example Group"
    op = invoke("--operator", "GROUP")
    assert len(op["results"]) == 1 and op["meta"]["missing_operators"] == 1
    assert "email_address" not in cli.URL
    for args in ([], ["--name", ""], ["--operator", "other"], ["--suburb", "unknown"], ["--name", "nowhere"]):
        invoke(*args, expected=2)
    for data in ([], SAMPLE[:-1], SAMPLE + SAMPLE, [{**SAMPLE[0], ":id": "row-b"}, SAMPLE[1]], {"next": 2}):
        invoke("--name", "court", sample=data, expected=6)
    for key, bad in [("suburb", None), ("operator", []), (":id", ""), ("address", "Other ACT 2999"),
                     (":updated_at", "2026-12-22T14:30:38Z"), ("phone_number", None), ("website", "  ")]:
        invoke("--name", "court", sample=[{**SAMPLE[0], key: bad}, SAMPLE[1]], expected=6)
    for invalid in ("2.5", 2.5, True):
        columns = [dict(c, cachedContents=dict(c["cachedContents"], non_null=invalid))
                   if c["fieldName"] == "village_name" else c for c in VIEW["columns"]]
        invoke("--name", "court", view=dict(VIEW, columns=columns), expected=6)
    for changes in ({"next": 2}, {"columns": []}, {"id": "other"}, {"rowsUpdatedAt": 1}, {"attribution": "other"}):
        invoke("--name", "court", view={**VIEW, **changes}, expected=6)
    invoke("--name", "court", view=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("--name", "court", sample=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke("--name", "court", sample=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


def check_redirects():
    from unittest import TestCase

    url = cli.URL
    path, query = url.split("?")
    canonical = path + "/?" + "&".join(reversed(query.split("&"))).replace("%24", "$")
    invalid = (path, url + "&page=2", path + "/other?" + query)
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"[]", "application/json", canonical)
        assert cli.fetch(url) == []
        for final in invalid:
            fetch.return_value = (b"[]", "application/json", final)
            with TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch(url)


if __name__ == "__main__":
    check_redirects()
    check_listings()
    raise SystemExit(main())
