#!/usr/bin/env python3
"""Offline catalogue, series and selection tests."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import BODY, SKILL, fixture

URL = "https://data.nt.gov.au/dataset/ab/resource/cd/download/example.csv"


def invoke(*args, body=BODY, count=1, title="December 2023", url=URL, failure=None, code=0,
           final=cli.SEARCH, extra="", dataset_extra="", redirect="", licence="Creative Commons Attribution",
           echo="title:&#34;Current - NT Crime Statistics&#34;"):
    name = "Current - NT Crime Statistics " + title
    path = "/dataset/current-nt-crime-statistics-" + title.lower().replace(" ", "-")
    listing = (f'<html><h1>{count} dataset found for &#34;{echo}&#34;</h1><h2 class="dataset-heading">'
               f'<a href="{path}" title="{name}">{name}</a></h2>{extra}</html>')
    page = (f'<html><h1 class="heading">{name}</h1>'
            f'<a href="/organization/example" title="Example">Example</a>'
            f'<a rel="dc:rights">{licence}</a>'
            f'<a class="heading" href="{path}/resource/cd" title="example.csv">CSV</a>'
            f'<a href="{url}">Download</a>{dataset_extra}</html>')
    replies = [(listing.encode(), "text/html", final),
               (page.encode(), "text/html", cli.ROOT + path + redirect), failure or (body, "text/csv", URL)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies) as fetch, patch("time.sleep") as delay, \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code, out.getvalue()
        assert all("/api/" not in call.args[0] for call in fetch.call_args_list)
        assert delay.call_count == max(0, fetch.call_count - 1)
        assert all(call.args == (10,) for call in delay.call_args_list)
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    path, query = cli.SEARCH.split("?")
    invoke(final=path.rstrip("/") + "/?" + "&".join(reversed(query.split("&"))).replace("%20", "+"))
    for final in (path, path + "?rows=2", cli.SEARCH + "&q=", path + "/other?" + query):
        invoke(final=final, code=6)
    header = BODY.splitlines(keepends=True)[0]
    invoke(body=header, code=6)
    invoke(body=BODY[:-1], code=6)
    invoke(extra="<a rel='next'>more</a>", code=6)
    invoke(redirect="/other", code=6)
    invoke(licence="Unknown", code=6)
    invoke(dataset_extra=f'<a href="{URL}">another CSV</a>', code=6)
    invoke(url=URL.replace("/cd/", "/ef/"), code=6)
    fixture()
    result = invoke("--region", "darwin", "--month", "2023-12")
    assert result["meta"]["recorded_offences"] == 70 and result["meta"]["provisional"]
    assert result["meta"]["as_at"] == "2026-12-01"
    assert result["results"][0]["breakdown"][1]["dv_involvement"] == "Yes"
    for damaged in (BODY.replace(b",46", b",  "), BODY.replace(b",46", b",-1"),
                    BODY.replace(b",No,", b",-,", 1), BODY + BODY.splitlines(keepends=True)[1]):
        data = invoke(body=damaged)
        assert data["meta"]["partial"] and data["meta"]["recorded_offences"] is None
        assert "2023-12" in data["meta"]["note"] and len(data["results"]) == 6
        assert invoke("--region", "Katherine", body=damaged)["meta"]["recorded_offences"] == 37
    invoke("--region", "Darwin", body=BODY.replace(b",46", b",  "), code=6)
    more = b"".join(BODY.splitlines(keepends=True)[1:])
    series = BODY + b"".join(more.replace(b",2023,12,", f",2024,{m},".encode()) for m in range(1, 4))
    assert not invoke("--month", "2023-12", body=series, title="March 2024")["meta"]["provisional"]
    assert invoke("--month", "2024-01", body=series, title="March 2024")["meta"]["provisional"]
    for args in (("--region", "unknown"), ("--month", "2023-11"), ("--month", "2023-13"),
                 ("--category", "00"), ("--category", "11"), ("--page", "2")):
        invoke(*args, code=2)
    invoke(echo="Current", code=6)
    area = invoke("--sa2", "‘Ēast–Arnhem’", "--category", "02")
    assert area["meta"]["recorded_offences"] == 5
    assert area["meta"]["statistical_area_2"] == "East Arnhem"
    assert area["results"][0]["region"] == "NT Balance"
    assert area["results"][0]["statistical_area_2"] == "East Arnhem"
    with patch.object(cli, "query", return_value=area), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--sa2", "East Arnhem"]) == 0
    assert "Statistical Area 2 East Arnhem" in out.getvalue()
    assert invoke("--region", "NT Balance", "--sa2", "Barkly")["meta"]["recorded_offences"] == 1
    for args in (("--region", "Darwin", "--sa2", "Barkly"), ("--sa2", " ’ "), ("--sa2", "Arnhem")):
        invoke(*args, code=2)
    for damaged in (BODY.replace(b",46", b""), BODY.replace(b"021 Serious", b"--- Serious", 1),
                    BODY.replace(b"1/12/2026", b"bad", 1), BODY.replace(b",Alligator,", b",,"),
                    BODY.replace(b",Darwin,", b",Other,", 1), BODY.replace(b",2023,12,", b",2023,13,", 1),
                    BODY.replace(b"02 Assault", b"02 Wrong", 1), BODY + b"bad,row\n"):
        recovered = invoke(body=damaged)
        meta = recovered["meta"]
        assert meta["partial"] and meta["recorded_offences"] is None
        assert meta["skipped_count"] == len(meta["skipped"]) == 1 and "row " in meta["skipped"][0]
        assert any(r["region"] == "Palmerston" and r["offences"] == 30 for r in recovered["results"])
    broken_quote = BODY.replace(b"1/12/2026", b'"1/12/2026', 1)
    salvaged = invoke(body=broken_quote)
    assert salvaged["meta"]["partial"] and salvaged["meta"]["skipped_count"] == 1
    assert "row 2" in salvaged["meta"]["skipped"][0] and len(salvaged["results"]) == 7
    invoke("--region", "Darwin", body=BODY.replace(b",46", b""), code=6)
    invoke(body=BODY.replace(b"1/12/2026", b"2/12/2026", 2), code=6)
    invoke("--sa2", "East Arnhem", body=BODY.replace(b"East Arnhem,5", b"East Arnhem,-"), code=6)
    # A bad Darwin assault count cannot explain a missing property damage entry.
    invoke("--category", "11", body=BODY.replace(b",46", b",-"), code=2)
    invoke("--sa2", "Missing", body=BODY + b"bad,row\n", code=6)
    # Missing SA2 column shifts the count into its place. The row could belong to East Arnhem.
    short = BODY + BODY.splitlines(keepends=True)[9].replace(b"East Arnhem,5", b"2")
    invoke("--sa2", "East Arnhem", body=short, code=6)
    # Different source labels must not silently collapse into one selected area.
    ambiguous = BODY.replace(b"Barkly", b"East-Arnhem")
    invoke("--sa2", "East Arnhem", body=ambiguous, code=6)
    # A quoted line break inside an offence type is one CSV record.
    multiline = BODY.replace(b"021 Serious Assault", b'"021 Serious\nAssault"', 1)
    whole = invoke(body=multiline)
    assert whole["meta"]["csv_rows"] == 15 and not whole["meta"]["partial"]
    assert whole["meta"]["recorded_offences"] == invoke()["meta"]["recorded_offences"]
    # One conflicting valid release date still represents two vintages.
    invoke(body=BODY.replace(b"1/12/2026", b"2/12/2026", 1), code=6)
    invoke(count=0, code=6)
    invoke(count=2, code=6)
    invoke(title="January 2024", code=6)
    invoke(url=URL.replace("download", "outside"), code=6)
    invoke(url=URL.replace("data.nt.gov.au", "example.org"), code=6)
    for bad in (b"", BODY + more, BODY.replace(b"Year", b"Added"), BODY.replace(b"Darwin", b"Other"),
                BODY.replace(b"2026", b"2099"), BODY.replace(b",No,", b",-,"),
                b"\n".join(r for r in BODY.splitlines() if b"Darwin" not in r)):
        invoke(body=bad, code=6)
    invoke(failure=cli.nzfetch.Blocked("403"), code=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="20"), code=4)
    assert limited["error"]["retry_after"] == "20"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(SKILL))
