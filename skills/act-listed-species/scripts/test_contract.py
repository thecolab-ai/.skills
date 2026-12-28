#!/usr/bin/env python3
"""Offline entry filtering, changing formats, truncation and access failures."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, SUMMARY, check_fixture


def invoke(*args, rows=SAMPLE, summary=SUMMARY, expected=0):
    with patch.object(cli.time, "sleep"), patch.object(
            cli, "fetch", side_effect=[[summary], rows]), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def check_names_and_taxonomy():
    orchids = invoke("--family", "“Orchidāceae”", "--subcategory", "orchid", "--list", "protected")
    assert len(orchids["results"]) == 2
    assert all(r["family"] == "Orchidaceae" and r["subcategory"] == "Orchid" for r in orchids["results"])
    invoke("--family", "Orchid", expected=2)
    invoke("--subcategory", "Orchid", "--group", "Bird", expected=2)
    invoke("--subcategory", " ’ ", expected=2)
    assert invoke("--subcategory", "ferns–and allies")["results"][0]["acttaxonid"] == "1581"
    # Ensure only the language name can match this query.
    rows = [SAMPLE[0], dict(SAMPLE[1], vernacularname=None), *SAMPLE[2:]]
    result = invoke("--name", "Gāng–gang", rows=rows)
    assert result["results"][0]["ngunnawalname"] == "Gang-Gang"
    assert "Winanggaay" in result["meta"]["name_credit"]
    with patch.object(cli.time, "sleep"), patch.object(cli, "fetch", side_effect=[[SUMMARY], rows]) as get, \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--name", "Gang gang"]) == 0
    assert all(k in get.call_args.args[0] for k in ("ngunnawalname", "family", "subcategory"))
    assert "Ngunnawal Gang-Gang" in out.getvalue() and "Winanggaay" in out.getvalue()
    assert "Family Cacatuidae | subcategory Parrot" in out.getvalue()


def check_partial():
    for field in ("scientificname", "listedas", "actconservationstatus", "sourcelist", ":updated_at",
                  "family", "subcategory", "eligibility_criteria"):
        rows = [{**SAMPLE[0], field: ""}, *SAMPLE[1:]]
        result = invoke("--name", "Gang", rows=rows)
        m = result["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["total"] == 4 and m["matched"] == 1
        assert "row 1" in m["skipped"][0] and "densum" in m["skipped"][0]
        assert invoke("--id", "1581", rows=rows, expected=6)["meta"]["skipped"] == m["skipped"]
    rows = [None, dict(SAMPLE[1], dateoflisting="31/02/2023"), *SAMPLE[2:]]
    partial = invoke("--list", "protected", rows=rows)
    assert len(partial["results"]) == 2 and partial["meta"]["skipped_count"] == 2
    assert "No entries" not in partial["meta"]["notice"]
    invoke("--list", "threatened", rows=rows, expected=6)
    duplicates = [*SAMPLE[:3], SAMPLE[2]]
    result = invoke("--group", "Plant", rows=duplicates)
    assert result["meta"]["skipped_count"] == 2 and len(result["results"]) == 1
    duplicates[-1] = dict(SAMPLE[2], eligibility_criteria=None)
    result = invoke("--group", "Plant", rows=duplicates)
    assert result["meta"]["skipped_count"] == 2 and len(result["results"]) == 1, result
    invoke("--id", "2145", rows=duplicates, expected=6)
    invoke("--group", "Bird", rows=[{**SAMPLE[0], ":updated_at": "2021-01-01T00:00:00Z"},
                                   *SAMPLE[1:]], expected=6)
    for target, code in (("protected", 0), ("threatened", 6)):
        with patch.object(cli.time, "sleep"), patch.object(cli, "fetch", side_effect=[[SUMMARY], rows]), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            assert cli.main(["--list", target]) == code
        text = (err if code else out).getvalue()
        assert "Skipped 2" in text and "Callocephalon fimbriatum" in text


def check_legacy_fields():
    from argparse import Namespace

    # The original projection did not include these optional fields.
    rows = [{k: v for k, v in r.items() if k not in ("family", "subcategory", "ngunnawalname")}
            for r in SAMPLE]
    assert len(invoke("--id", "2145", rows=rows)["results"]) == 2
    assert invoke("--name", "Gāng–gang", rows=rows)["results"][0]["acttaxonid"] == "154"
    args = Namespace(id="2145", name=None, group=None, status=None, list=None)
    with patch.object(cli.time, "sleep"), patch.object(cli, "fetch", side_effect=[[SUMMARY], rows]):
        assert len(cli.lookup(args, {})["results"]) == 2
    invoke("--family", "Orchidaceae", rows=rows, expected=6)
    invoke("--subcategory", "Orchid", rows=rows, expected=6)
    rows[-1] = SAMPLE[-1]
    result = invoke("--subcategory", "Orchid", rows=rows)
    assert result["meta"]["skipped_count"] == 3 and len(result["results"]) == 1


def main():
    from cli import plain
    assert plain("Hawke’s Bay 2026–27") == plain("Hawkes Bay 2026-27")
    assert plain("Türkiye") == plain("Turkiye") and not plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    data = invoke("--id", "2145")
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == 4
    assert {r["listedas"] for r in data["results"]} == {"Spiranthes alticola", "Spiranthes australis"}
    moss = invoke("--name", "deuterodensum", "--list", "protected")["results"][0]
    assert moss["eligibility_criteria"] == "3(a)" and moss["dateoflisting"] is None
    assert "Name changed" in moss["taxonnotes"]
    assert invoke("--status", "ENDANGERED", "--group", "bird")["results"][0]["acttaxonid"] == "154"
    for args in ([], ["--id", "x"], ["--name", " "], ["--name", "unknown"], ["--group", "unknown"],
                 ["--status", "unknown"], ["--list", "other"], ["--id", "154", "--group", "Plant"]):
        invoke(*args, expected=2)
    query = ["--name", "Gang"]
    for rows in ([], SAMPLE[:-1], [SAMPLE[0]] * len(SAMPLE)):
        invoke(*query, rows=rows, expected=6)
    check_partial()
    check_legacy_fields()
    check_names_and_taxonomy()
    for stamp in ("2020-01-01T00:00:00Z", "2099-12-01T12:00:00Z"):
        data = invoke(*query, rows=[{**r, ":updated_at": stamp} for r in SAMPLE],
                      summary=dict(SUMMARY, max_updated_at=stamp), expected=6 if stamp.startswith("2099") else 0)
        if "error" not in data:
            assert "over one year" in data["meta"]["notice"]
    invoke(*query, rows=cli.nzfetch.Blocked("403"), expected=4)
    invoke(*query, rows=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(*query, rows=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


def check_empty():
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    summary = (fixtures / "empty-summary.json").read_bytes()
    rows = (fixtures / "empty-rows.json").read_bytes()

    def reply(url, **kwargs):
        from urllib.parse import parse_qsl, urlencode
        params = parse_qsl(url.split("?")[1])
        final = cli.URL + "/?" + urlencode(params[::-1])
        return (summary if len(params) == 1 else rows), "application/json", final

    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli.time, "sleep"), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            assert cli.main(["--id", "2145"] + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No entries listed" in out.getvalue()
    empty = invoke("--id", "2145", rows=[], summary={"count": "0", "max_updated_at": None})
    assert not empty["results"] and "No entries listed" in empty["meta"]["notice"]
    for bad in (dict(SUMMARY, count="0"), {"count": "0", "error": "maintenance"}, {}):
        invoke("--id", "2145", rows=[], summary=bad, expected=6)
    for final in (cli.URL, cli.URL + "?$select=*", cli.URL + "?$select=*&$limit=1"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(rows, "application/json", final)):
            with redirect_stdout(io.StringIO()) as out, patch.object(cli.time, "sleep"):
                assert cli.main(["--id", "2145", "--json"]) == 6
        assert "Redirect" in json.loads(out.getvalue())["error"]["message"]
    for raw in (b"", b"{}", b"<html>Maintenance</html>"):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (raw, "", url)):
            with redirect_stdout(io.StringIO()):
                assert cli.main(["--id", "2145", "--json"]) == 6
    rows = [r for r in SAMPLE if r["sourcelist"] == "TNSL"]
    summary = dict(SUMMARY, count=str(len(rows)))
    mixed = invoke("--list", "threatened", rows=rows, summary=summary)
    assert mixed["results"] and "No entries listed for Protected" in mixed["meta"]["notice"]
    assert not invoke("--list", "protected", rows=rows, summary=summary)["results"]

if __name__ == "__main__":
    check_empty()
    raise SystemExit(main())
