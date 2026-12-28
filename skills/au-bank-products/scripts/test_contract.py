#!/usr/bin/env python3
"""Offline repository and bank product contracts."""
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch

    from smoke_test import run
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    for bank, file, extra in (("anz", "empty.json", "&brand=Zzxqnonexistent"),
                              ("nab", "empty-nab.json", "&brand=Zzxqnonexistent"),
                              ("commbank", "empty-updated.json", "&updated-since=2099-01-01T00%3A00%3A00Z")):
        empty = json.loads((fixtures / file).read_text())
        base = cli.BANKS[bank][1] + "/banking/products"
        url = base + "?effective=CURRENT&page-size=100&page=1"
        cli.verify_empty(empty, url + extra, 1)
        # A filtered self link cannot prove the full catalogue is empty.
        with patch.object(cli, "fetch_json", return_value=empty):
            assert run(bank)[0] == 6
        empty["links"]["self"] = url
        body = json.dumps(empty).encode()
        conflict = body.replace(b'"products": []', b'"products": [{}], "products": []')
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(conflict, "application/json", url)):
            assert run(bank)[0] == 6
        final = base + "/?page=1&effective=CURRENT&page-size=100"
        for flags in ([], ["--json"]):
            with (patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", final)),
                  redirect_stdout(io.StringIO()) as out):
                assert cli.main([bank, *flags]) == 0, out.getvalue()
            assert "None listed" in out.getvalue()
            assert json.loads(out.getvalue())["results"] == []
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", base)):
            assert run(bank)[0] == 6
        for bad in (dict(empty, links={}), dict(empty, meta=dict(totalRecords=0, totalPages=1)),
                    dict(empty, links=dict(self=url, next="page2"))):
            with patch.object(cli, "fetch_json", return_value=bad):
                assert run(bank)[0] == 6


def check_paging(duplicate=False):
    import cli
    from smoke_test import page, run
    from unittest.mock import patch
    row = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    first = page([dict(row, lastUpdated=None) if duplicate else dict(row, productId="other")], 2, 2, True)
    second = page([row], 2, 2)
    first["links"]["next"] = (second if duplicate else first)["links"]["self"]
    with patch.object(cli, "fetch_json", side_effect=[first, second]):
        assert run("anz")[0] == 6


def check_rate_conditions():
    import cli
    from smoke_test import page, run
    from unittest.mock import patch
    row = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    base, bonus = row["depositRates"]
    tier = dict(name="Balance", unitOfMeasure="DOLLAR", minimumValue="0.00")
    for bad in (dict(tiers=[{"name": "Balance"}]), dict(applicabilityConditions=[{"additionalValue": "10"}]),
                dict(tiers=[dict(tier, applicabilityConditions=[None])]),
                dict(tiers=[dict(tier, minimumValue="unknown")]),
                dict(tiers=[dict(tier, maximumValue={})])):
        detail = dict(row, depositRates=[base, dict(bonus, **bad)])
        with patch.object(cli, "fetch_json", side_effect=[page([row]), {"data": detail}]):
            code, data = run("anz", "--id", row["productId"])
            assert code == 0 and data["results"][0]["depositRates"] == [base]
            assert data["meta"]["skipped"] == ["depositRates row 2 BONUS"]


def check_products():
    import cli
    from smoke_test import page, run
    from unittest.mock import patch
    row = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    summary = {k: v for k, v in row.items() if k not in ("depositRates", "fees")}
    summary.update(description="Account with conditions", brandName="Example")
    other = dict(summary, productId="other", name="Fixed", productCategory="TERM_DEPOSITS")
    bad = dict(summary, productId="bad", name="Broken", lastUpdated=None)
    with patch.object(cli, "fetch_json") as fetch:
        fetch.return_value = page([summary, other, bad, None], 4)
        for query in ("term deposits", "Tērm–“Deposits”", "TERM_DEPOSITS"):
            code, data = run("anz", "--search", query)
            assert not code and data["results"] == [other]
            meta = data["meta"]
            assert meta["catalogue_total"] == 4 and meta["skipped_count"] == 2 and meta["partial"]
            assert "bad Broken" in meta["skipped"][0] and "product 4" in meta["skipped"][1]
        assert run("anz", "--search", "_")[0] == 2
        assert run("anz", "--search", "broken")[0] == 6
        assert run("anz", "--id", "bad")[0] == 6
        fetch.return_value = dict(page([summary]), links={})
        assert run("anz")[0] == 6
        args = ("anz", "--id", row["productId"])
        fetch.side_effect = [page([summary]), {"data": row, "links": {"self": cli.BANKS["anz"][1]}}]
        assert run(*args)[0] == 6
        broken = dict(row, fees=[{}], features=[{"foo": 1}], eligibility=[None], constraints=[{}])
        fetch.side_effect = [page([summary]), {"data": broken}]
        code, data = run(*args)
        assert not code and data["meta"]["skipped_count"] == 4
        assert data["results"][0]["depositRates"] == row["depositRates"] and data["results"][0]["fees"] == []
        detail = dict(row, fees=[{"name": "Bad fee"}] + row["fees"],
                      depositRates=row["depositRates"] + [dict(row["depositRates"][1], tiers=[None])])
        fetch.side_effect = [page([bad], 2, 2, True), page([summary], 2, 2), {"data": detail}]
        code, data = run(*args)
        assert not code and data["results"] == [row]
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 3 and meta["catalogue_total"] == 2
        assert "Bad fee" in meta["notice"] and "depositRates row 3 BONUS" in meta["notice"]


if __name__ == "__main__":
    check_paging()
    check_paging(duplicate=True)
    check_rate_conditions()
    check_products()
    check_empty()
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
