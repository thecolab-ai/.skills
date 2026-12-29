#!/usr/bin/env python3
"""Offline repository and AUSTRAC fixture checks."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import fixtures  # noqa: E402


def check_empty_listing():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch
    folder = Path(__file__).resolve().parents[1] / "tests/fixtures"

    def invoke(register, source, options, final=None):
        output = io.StringIO()

        def reply(url, **kwargs):
            return json.dumps(source).encode(), "application/json", final or url

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply), redirect_stdout(output):
            code = cli.main([register, "Zqxjvbnmissing", *options])
        return code, output.getvalue()

    refusal = {"status": "FAILURE", "code": "403", "error": "Source refused request"}
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw:
                      (json.dumps(refusal).encode(), "application/json", url)) as fetch:
        data = cli.run(["vasp", "Māori"])
    assert "searchTerm=Maori&" in fetch.call_args.args[0] and data["meta"]["query"] == "Māori"
    assert data["error"]["code"] == 4 and data["results"] == []
    assert "Source refused request" not in data["error"]["message"]

    for register, base in cli.REGISTERS.items():
        empty = json.loads((folder / f"empty-{register}.json").read_text())
        query = empty["_links"]["self"]["href"].split("?")[1]
        final = base + "remitters?" + "&".join(reversed(query.split("&")))
        code, raw = invoke(register, empty, ["--json"], final)
        assert code == 0 and json.loads(raw)["results"] == [] and "No register matches listed" in raw
        code, text = invoke(register, empty, [])
        assert code == 0 and "No register matches listed" in text
        for bad in (dict(empty, content=dict(data=[], totalCount=1)), dict(empty, error="maintenance"),
                    dict(empty, _links=dict(empty["_links"], next={})), dict(empty, content={}),
                    dict(empty, content=dict(empty["content"], error="outage"))):
            assert invoke(register, bad, ["--json"])[0] == 6
        for wrong in (base, base + "remitters/", final.replace("page=0", "page=1"),
                      final.replace("Zqxjvbnmissing", "other"), final + "&searchTerm="):
            assert invoke(register, empty, ["--json"], wrong)[0] == 6


def check_pasted_queries():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch
    from urllib.parse import parse_qs, urlsplit

    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    payload = json.loads(sample.read_text())
    row = payload["content"]["data"][0]
    row.update(tradingNames=["Example", "", "Example", "Two"], acn="012345678", abn="12012345678")

    def reply(url, **kwargs):
        payload["_links"]["self"]["href"] = url.replace("/vaspr/", "/")
        return json.dumps(payload).encode(), "application/json", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply) as get:
        for pasted, expected in (("12 012 345 678", row["abn"]), ("ABN: 12.012.345.678", row["abn"]),
                                 ("012–345–678", row["acn"]), ("ACN 012 345 678", row["acn"]),
                                 ("“Exāmple”", "Example"), ("O’Name—Pay", "O'Name-Pay")):
            data = cli.run(["vasp", pasted])
            assert parse_qs(urlsplit(get.call_args.args[0]).query)["searchTerm"] == [expected]
            assert data["meta"]["query"] == pasted and data["meta"]["search_term"] == expected
            assert data["results"][0]["trading_names"] == ["Example", "Two"]
        assert cli.run(["vasp", "ARBN 012 345 678"])["error"]["code"] == 6
        row["arbn"] = "098765432"
        assert cli.run(["vasp", "ARBN 098 765 432"])["results"][0]["arbn"] == "098765432"
        row["acn"] = "999999999"
        assert cli.run(["vasp", "012 345 678"])["error"]["code"] == 6
        get.reset_mock()
        for invalid in ("ABN 012 345 678", "123–456", "“ā”", "ACN 12 012 345 678"):
            assert cli.run(["vasp", invalid])["error"]["code"] == 2
        get.assert_not_called()
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["vasp", "Exāmple"]) == 0
        assert "Searched for Example" in out.getvalue()


def check_response_status():
    import cli
    from unittest.mock import patch
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    payload = json.loads(sample.read_text())
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw:
                      (json.dumps(payload).encode(), "application/json", url)):
        for code, expected in ((403, 4), ("503", 5), ("unknown", 6)):
            payload.update(status="FAILURE", code=code)
            data = cli.run(["vasp", "Example"])
            assert not data["results"] and data["error"]["code"] == expected


def check_identifier_whitespace():
    import cli
    from unittest.mock import patch
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    payload = json.loads(sample.read_text())
    payload["content"]["data"][0]["acn"] = " 012345678 "
    link = payload["_links"]["self"]
    link["href"] = link["href"].replace("searchTerm=Example", "searchTerm=012345678")
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw:
                      (json.dumps(payload).encode(), "application/json", url)):
        data = cli.run(["vasp", "ACN 012 345 678"])
        assert data["results"] and data["results"][0]["acn"] == "012345678"


if __name__ == "__main__":
    check_response_status()
    check_identifier_whitespace()
    check_pasted_queries()
    check_empty_listing()
    audit = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(audit, ensure_ascii=False))
    fixtures()
    raise SystemExit(0 if audit["ok"] else 1)
