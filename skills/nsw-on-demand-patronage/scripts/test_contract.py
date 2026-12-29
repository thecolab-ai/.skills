#!/usr/bin/env python3
"""Offline tests for monthly reports, name changes and incomplete files."""
import io
import json
import zlib
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import TRIPS, NAMES, fixtures, workbook


def check(code, *argv, csv=TRIPS, plain=False, book=workbook(), size=None, failure=None, catalogue=cli.CATALOGUE, final=cli.URL):
    out = io.StringIO()
    resources = [dict(url=cli.URL, format="CSV", size=size or len(csv), last_modified="2026-12-15"),
                 dict(url=cli.MAPPING, format="XLSX", size=len(book), last_modified="2025-07-23")]
    source = dict(success=True, result=dict(name="on-demand-patronage", resources=resources))
    replies = [failure or (json.dumps(source).encode(), "", catalogue), (csv, "", final), (book, "", cli.MAPPING)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), redirect_stdout(out):
        assert cli.main(list(argv) if plain else [*argv, "--json"]) == code, out.getvalue()[:360]
    if plain:
        return out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    header = TRIPS.splitlines()[0]
    check(6, csv=header)
    check(6, csv=TRIPS.splitlines(True)[0])
    check(6, catalogue=cli.CATALOGUE.split("?")[0])
    check(6, final=cli.MAPPING)
    check(0, catalogue=cli.CATALOGUE.replace("?", "/?"))
    assert check(0, "--name", "cavanagh")["results"][0]["successful_trips"] == 8165
    assert check(0, "--name", "Cooee - The", book=workbook(NAMES.replace("Cooee -", "Cooée –")))["results"][0]["contract"] == "M01"
    check(2, "--name", "—")
    assert check(0, "--name", "M and M Kāne")["results"][0]["contract"] == "r12"
    # An ampersand can stand for the word "and", never the end of "Demand".
    extra = workbook(NAMES.replace("The Ponds", "The Ponds On Demand"))
    assert [r["contract"] for r in check(0, "--name", "&", book=extra)["results"]] == ["R06", "r12"]
    assert check(0, "--name", "M & M", book=workbook(NAMES.replace("M & M", "M and M")))["results"][0]["contract"] == "r12"
    # A worksheet can omit a blank physical row between valid mappings.
    gap = workbook(NAMES.replace("R06,", "\nR06,"))
    assert check(0, "--contract", "R12", book=gap)["results"][0]["successful_trips"] == 433
    assert check(0, book=workbook(explicit_rows=False))["meta"]["returned"] == 3
    comma = workbook(NAMES.replace("M & M Kane - Holbrook On Demand", '"M & M Kane - Holbrook, Albury"'))
    assert check(0, "--name", "Holbrook Albury", book=comma)["results"][0]["contract"] == "r12"
    check(2, "--name", ",")
    history = TRIPS + b"P10,2019-12,1409\n"
    data = check(0, "--contract", "P10", "--history", csv=history)
    assert data["meta"]["month"] is None and data["meta"]["total"] == 5
    assert [(r["month"], r["successful_trips"]) for r in data["results"]] == [("2019-12", 1409), ("2020-01", 0)]
    assert "2019-12 | P10" in check(0, "--history", csv=history, plain=True)
    check(2, "--history", "--month", "2020-01")
    assert check(0, "--contract", "m01")["results"][0]["updated_name"] is None
    assert check(0, "--month", "2020-01", "--contract", "P10")["results"][0]["successful_trips"] == 0
    assert check(0, csv=TRIPS.replace(b"2026", b"2022"))["meta"]["possibly_stale"]
    check(2, "--month", "2026-13")
    check(2, "--contract", "unknown")
    check(2, "--contract", "P10")
    check(2, "--name", "missing")
    check(2, "--name", " ")
    for count in (b"", b"bad", b"-1"):
        data = check(0, csv=TRIPS.replace(b"433", count))
        assert "r12" in str(data["warnings"]).lower() and data["meta"]["partial"]
        assert next(r for r in data["results"] if r["contract"].lower() == "r12")["successful_trips"] is None
        assert check(0, "--contract", "M01", csv=TRIPS.replace(b"433", count))["results"][0]["successful_trips"]
    for old, new in ((b"2026", b"2099"), (b"TOTAL", b"NEW")):
        check(6, csv=TRIPS.replace(old, new))
    for new, skipped in ((b"R12", 2), (b"NONE", 1), (b"", 1)):
        changed = TRIPS.replace(b"M01", new)
        data = check(0, csv=changed)
        assert data["meta"]["skipped"] == skipped and "CSV line 2" in str(data["warnings"])
        assert data["meta"]["returned"] == 3 - skipped
        check(6, "--contract", "M01", csv=changed)
    assert check(0, csv=TRIPS + b"incomplete\n")["meta"]["skipped"] == 1
    check(6, csv=TRIPS.replace(b"2026", b"2022") + b"NONE,2022-12,1\n")
    check(6, csv=TRIPS[:-1])
    check(6, csv=b"")
    check(6, size=1)
    check(6, book=b"blocked")
    with patch.object(cli.zipfile.ZipFile, "read", side_effect=zlib.error("invalid block type")):
        check(6)
    check(6, book=workbook(NAMES.replace("Contract Code", "Code")))
    duplicate = check(0, book=workbook(NAMES.replace("R12", "R06")))
    assert duplicate["meta"]["skipped"] == 4 and "mapping row 5" in str(duplicate["warnings"])
    assert [r["contract"] for r in duplicate["results"]] == ["M01"]
    # A missing original name does not make a conflicting updated name safe to ignore.
    for text in (NAMES + "R12,,extra\n", NAMES.replace("R12,", "R12,,extra\nR12,")):
        ambiguous = check(0, book=workbook(text))
        assert ambiguous["meta"]["skipped"] == 3
        assert [r["contract"] for r in ambiguous["results"]] == ["M01", "R06"]
    missing = check(0, book=workbook(NAMES.replace("Regional Buses - Holbrook", "")))
    assert missing["meta"]["skipped"] == 2 and "r12" in str(missing["warnings"])
    check(4, failure=cli.nzfetch.Blocked("403"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
