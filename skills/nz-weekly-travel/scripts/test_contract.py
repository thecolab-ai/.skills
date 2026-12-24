#!/usr/bin/env python3
"""Check date selection, rounding, published totals and missing categories offline."""
from datetime import datetime
import io
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
FOLDER = SKILL / "tests/fixtures"
PAGE = (FOLDER / "indicator.html").read_text(encoding="utf-8")
VISITOR = (FOLDER / "Visitor.csv").read_text(encoding="utf-8")
RESIDENT = (FOLDER / "Resident.csv").read_text(encoding="utf-8")
FILTERS = ["--country", "australia", "--port", "Auckland airport", "--purpose", "Holiday/vacation"]


def archive(visitor=VISITOR):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("VisitorArrivals 22Nov2026.csv", visitor)
        z.writestr("ResidentArrivals 22Nov2026.csv", RESIDENT)
    return buf.getvalue()


def read(*args, page=PAGE, download=None):
    if download is None:
        download = archive()
    result = download if isinstance(download, Exception) else (download, "", "")
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[result]), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 23)), \
            patch.object(cli.time, "sleep"):
        return cli.run([*args, "--json"])


def fixtures():
    old = read("visitors", page=PAGE.replace("13 January 2027", "22 December 2026"))
    assert "Stale" in old["meta"]["notice"] and old["results"][0]["arrivals"] == 83030
    extra = VISITOR.splitlines()[3].replace(",3,", ",5,").replace("Australia", "Austrália")
    both = read("visitors", *FILTERS, download=archive(VISITOR.rstrip() + "\n" + extra + "\n"))
    assert [r["categories"]["Country_of_residence"] for r in both["results"]] == ["Australia", "Austrália"]
    out = read("visitors")
    assert out["results"][0]["arrivals"] == 83030 and out["meta"]["latest_data"] == "2026-11-22"
    assert out["meta"]["updated"] == "2026-12-16" and out["meta"]["csv_rows"] == 4
    assert read("visitors", *FILTERS)["results"][0]["arrivals"] == 4810
    row, = read("residents", "--week", "2026-11-15", *FILTERS)["results"]
    assert row["arrivals"] == 5020 and row["categories"]["Main_country_visited"] == "Australia"
    assert row["categories"]["Length_of_absence"] == "Total"


def hostile():
    for args in (["other"], ["visitors", "--week", "2026-11-14"], ["visitors", "--week", "2026-01-04"],
                 ["visitors", "--purpose", "Other"], ["visitors", "--port", "Unknown"],
                 ["visitors", "--country", "Australia"]):
        assert read(*args)["error"]["code"] == 2
    for bad in (VISITOR.replace("83030", "1"), VISITOR.replace("2026-11-15", "2026-11-08"),
                VISITOR.replace("Visitor", "Resident"), VISITOR.replace("Count", "Count_thousands"),
                VISITOR.replace(",3,", ",4,"), VISITOR.replace('"P"', '"F"'), "",
                VISITOR.rsplit("\n", 2)[0]):
        out = read("visitors", download=archive(bad))
        assert not out["results"] and out["error"]["code"] == 6
    for page in ("", PAGE[:-10],
                 PAGE.replace("22 November", "29 November"), PAGE.replace("/assets/", "//other/")):
        assert read("visitors", page=page)["error"]["code"] == 6
    assert read("visitors", download=archive()[:-15])["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        failure = read("visitors", download=exc)
        assert failure["error"]["code"] == code
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert failure["error"]["retry_after"] == "45"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
