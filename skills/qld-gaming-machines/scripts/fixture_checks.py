"""Trimmed portal data with synthetic catalogue and transport faults."""
import hashlib
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import assert_empty_text

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def run(*args, expected=0):
    out = io.StringIO()
    with redirect_stdout(out):
        rc = cli.main([*args, "--json"])
    payload = json.loads(out.getvalue())
    assert rc == expected and payload["meta"]["retrieved_at"].endswith("Z"), payload
    if expected:
        assert payload["error"]["code"] == rc and payload["results"] == []
    return payload



def check_fixtures():
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_json") as fetch, \
            patch.object(cli.nzfetch, "fetch_bytes") as download:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=cli.AEST)

        def sample(scope, raw=None):
            data = (FIXTURES / f"{scope}.csv").read_bytes() if raw is None else raw
            slug, resource = cli.SOURCES[scope]
            link = cli.BASE + "sample/resource/" + resource + "/download/example.csv"
            digest = hashlib.md5(data, usedforsecurity=False).hexdigest()
            entry = dict(id=resource, format="CSV", url=link, hash=digest, state="active")
            licence = "CC-BY-4.0" if scope == "sa2" else "CC-BY-3.0"
            fetch.return_value = dict(success=True, result=dict(name=slug, id="sample", state="active",
                                                                 license_id=licence, resources=[entry]))
            download.return_value = (data, "text/csv", link)
            return data

        sample("state")
        data = run("2026-11")
        assert data["meta"]["source_rows"] == 2 and data["meta"]["complete"]
        assert data["results"][0]["metered_win_aud"] == "330911628.45"
        past = run("2020-04")["results"][0]
        assert past["operational_sites"] is None and past["publication"] == "blank"
        run("2027-01", expected=2)
        run("2026-13", expected=2)
        run("2026-11", "--lga", "", expected=2)
        sample("lga")
        row = run("2026-11", "--lga", "winton")["results"][0]
        assert row["approved_sites"] == 2 and row["metered_win_aud"] is None and row["publication"] == "blank"
        assert run("2005-06", "--lga", "Redland")["results"][0]["operational_machines"] == 1156
        run("2026-11", "--lga", "missing", expected=2)
        args = ("2026-11", "--sa2", "Brisbane")
        raw = sample("sa2")
        a, b = run(*args)["results"]
        assert a["operational_machines"] == 192 and a["metered_win_aud"] == "2167247.71"
        assert b["metered_win_aud"] is None and b["publication"] == "not released"
        download.return_value = (raw[:-12], "text/csv", "")
        run(*args, expected=6)
        for bad in (b"", raw.splitlines()[0] + b"\nbad", raw.replace(b"SA2 Region", b"LGA Region"),
                    raw.replace(b"Not Released", b"TBC"),
                    raw.replace(b"2026", b"2027"), raw + raw.splitlines()[-1], raw + b"bad"):
            sample("sa2", bad)
            run(*args, expected=6)
        for scope, *option in (("sa2", "--sa2", "Brisbane"), ("lga", "--lga", "Winton"), ("state",)):
            sample(scope, (FIXTURES / f"{scope}.csv").read_bytes().splitlines()[0] + b"\n")
            empty = run("2026-11", *option)
            assert empty["results"] == [] and empty["meta"]["source_rows"] == 0
            assert_empty_text(cli.main, ["2026-11", *option], "No statistics listed")
        raw = sample("sa2")
        name = "resources/" + cli.SOURCES["sa2"][1] + "/example.csv?ETag=1"
        for final, code in (("https://www.data.qld.gov.au/ckan-opendata-attachments-prod/" + name, 0),
                            ("https://www.data.qld.gov.au/", 6), ("https://example.org/store/" + name, 6)):
            download.return_value = (raw, "text/csv", final)
            run(*args, expected=code)
        sample("sa2")
        fetch.return_value["result"]["resources"][0]["url"] = "https://example.org/export"
        run(*args, expected=6)
        for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = exc
            failure = run(*args, expected=code)
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "120"
    print("[PASS] three releases, suppressed vs blank, date lag, checksum, corrupt data and network")
