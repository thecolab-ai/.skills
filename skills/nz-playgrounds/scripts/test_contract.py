#!/usr/bin/env python3
"""Test playground selection, incomplete pages, dates and errors offline."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

import cli
from smoke_test import DATA, IDS, LAYER, ROOT, fixtures
from contract_test import run_contract_test

ARGS = ["--address", "Dunedin"]

FIXTURES = ROOT / "tests/fixtures"
EMPTY = json.loads((FIXTURES / "empty.json").read_text())


def check(code, args=ARGS, layer=LAYER, ids=IDS, data=DATA, index=DATA):
    replies = [layer, ids, index, data]
    with patch.object(cli, "fetch_json", side_effect=replies):
        result = cli.lookup([*args, "--json"])
    assert result.get("error", {}).get("code", 0) == code, result
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.URL
    if code:
        assert result["results"] == []
    return result


def checks():
    fixtures()
    mixed_names = deepcopy(DATA)
    for feature, address in zip(mixed_names["features"], ["Ōtāhuhu", "Otahuhu"]):
        feature["attributes"].update(Address=address, Playground="Ōwairaka\u00a0Park\u200bPlayground")
    for args in (["--address", "Otahuhu"], ["--name", "Owairaka Park Playground"]):
        assert len(check(0, args, index=mixed_names, data=mixed_names)["results"]) == 2
    for feature in mixed_names["features"]:
        feature["attributes"]["Playground"] = "O’Connor Grant's Bush"
    for fragment in ("OConnor Grants", "O'Connor Grant’s"):
        assert len(check(0, ["--name", fragment], index=mixed_names, data=mixed_names)["results"]) == 2
    result = check(0)
    assert result["meta"]["paging_complete"] and result["meta"]["total"] == 2
    ids = dict(IDS, objectIds=[769, *range(1, 21), 759])
    index = dict(DATA, features=DATA["features"] + [
        {"attributes": {"FID2": i, "Address": "Dunedin"}} for i in range(1, 21)])
    check(6, ids=ids, index=DATA)
    damaged = deepcopy(DATA)
    del damaged["features"][0]["attributes"]["Address"]
    remaining = dict(DATA, features=DATA["features"][1:])
    for bad in (damaged, dict(DATA, features=[None, *remaining["features"]])):
        partial = check(0, index=bad, data=remaining)
        assert partial["results"] == result["results"][1:]
        assert partial["meta"]["skipped_ids"] == [759] and partial["meta"]["skipped_count"] == 1
        assert not partial["meta"]["paging_complete"] and "759" in partial["meta"]["warning"]
        check(6, ["--address", "Larnach"], index=bad)
    partial = check(0, data=dict(DATA, features=[*remaining["features"], {}]))
    assert partial["meta"]["skipped_ids"] == [759] and partial["results"] == result["results"][1:]
    page = check(0, [*ARGS, "--page", "2"], ids=ids, index=index, data=dict(DATA, features=DATA["features"][::-1]))
    assert page["results"] == result["results"] and not page["meta"]["has_more"]
    assert not page["meta"]["paging_complete"]
    check(0, ["--name", "street"], ids=IDS)
    numbered = deepcopy(DATA["features"][0])
    name = "Marlborough Park, Glenfield #2"
    numbered["attributes"].update(FID2=210, Playground=name)
    sample = dict(DATA, features=[numbered])
    match = check(0, ["--name", name], ids=dict(IDS, objectIds=[210]), index=sample, data=sample)
    assert match["results"][0]["id"] == 210
    assert check(0, ["--name", "Marlborough Park Glenfield #2"], ids=dict(IDS, objectIds=[210]),
                 index=sample, data=sample)["results"] == match["results"]
    mixed = deepcopy(DATA)
    mixed["features"][1]["attributes"]["Year_photograph_taken"] = 9999
    rows = check(0, data=mixed)["results"]
    assert rows[0] == result["results"][0] and rows[1]["photo_year"] is None
    assert "9999" in rows[1]["photo_year_warning"]
    name = "Anderson Park_Mt Albert"
    numbered["attributes"].update(FID2=22, Playground=name)
    with patch.object(cli, "fetch", side_effect=[LAYER, dict(IDS, objectIds=[22]), sample, sample]) as fetch:
        assert cli.lookup(["--name", "Anderson Park Mt. Albert"])["results"][0]["id"] == 22
        assert fetch.call_args_list[2].kwargs["outFields"] == "FID2,Playground"
    for args in ([], ["--name", "_%"], ["--address", ""], [*ARGS, "--page", "0"], [*ARGS, "--page", "2"]):
        check(2, args)
    check(2, ["--name", "unknown"])
    check(2, args=[*ARGS, "--page", "2"], ids=EMPTY)
    check(6, ids=dict(IDS, objectIds=[759, 759]))
    check(6, ids=dict(IDS, count=len(IDS["objectIds"]) + 1))
    check(6, layer=dict(LAYER, fields=LAYER["fields"][:-1]))
    check(6, layer=dict(LAYER, editingInfo={"dataLastEditDate": 9999999999999}))
    check(6, data=dict(DATA, features=DATA["features"][:1]))
    check(6, data=dict(DATA, fields=[{"name": "FID2"}, {"name": "Address"}]))
    check(6, index=dict(DATA, fields=LAYER["fields"]))
    check(6, data=dict(DATA, exceededTransferLimit=True))
    check(6, data={"error": {"code": 400}})
    for year in (0, 2032, "unknown", None):
        bad = deepcopy(DATA)
        bad["features"][0]["attributes"].update(Year_photograph_taken=year, Parking=[])
        rows = check(0, data=bad)["results"]
        assert rows[0]["photo_year"] is None and rows[0]["photo_year_warning"]
        assert rows[0]["parking"] is None and rows[1] == result["results"][1]
    bad = deepcopy(DATA)
    bad["features"][0]["attributes"]["Playground"] = ""
    partial = check(0, data=bad)
    assert str(bad["features"][0]["attributes"]["FID2"]) in partial["meta"]["warning"].split("IDs ")[1]
    assert len(partial["results"]) == 1 and "omitted" in partial["meta"]["warning"]
    for change in ({"Address": "other"}, {"FID2": 769}):
        bad = deepcopy(DATA)
        bad["features"][0]["attributes"].update(change)
        check(6, data=bad)
    check(4, layer=cli.nzfetch.Blocked("403"))
    assert check(4, ids=cli.nzfetch.RateLimited("429", retry_after="20"))["error"]["retry_after"] == "20"
    check(5, data=cli.nzfetch.FetchError("timeout"))


def check_amenities():
    sample = deepcopy(DATA)
    sample["features"][0]["attributes"].update(
        Month_photograph_taken="Sept", Public_toilets="Yes", Drinking_fountain="No", Surface="bark",
        Seating="Yes", Picnic_table="No", Other_amenities="bench", Accessible_equipment="swing")
    sample["features"][1]["attributes"]["Month_photograph_taken"] = "2024"
    with patch.object(cli, "fetch", side_effect=[LAYER, IDS, DATA, sample]) as fetch:
        response = cli.lookup(ARGS)
        row, other = response["results"]
        assert "Month_photograph_taken" in fetch.call_args_list[-1].kwargs["outFields"].split(",")
    assert row["photo_month"] == "Sept" and row["surface"] == "bark"
    assert row["public_toilets"] == row["seating"] == "Yes"
    assert row["drinking_fountain"] == row["picnic_table"] == "No"
    assert row["other_amenities"] == "bench" and row["accessible_equipment"] == "swing"
    assert other["photo_month"] is other["seating"] is None
    assert other["unreadable_fields"] == ["photo_month"]
    assert response["meta"]["paging_complete"] and not response["meta"]["has_more"]
    assert "unreadable_fields" in response["meta"]["warning"]


def check_empty_results():
    import io
    from contextlib import redirect_stdout
    for bad in ({"objectIds": []}, dict(EMPTY, count=1), dict(EMPTY, nextPage=2)):
        check(6, ids=bad)
    for flags in (["--json"], []):
        with patch.object(cli, "fetch_json", side_effect=[LAYER, EMPTY]), redirect_stdout(io.StringIO()) as out:
            assert cli.main([*ARGS, *flags]) == 0
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No playgrounds listed" in out.getvalue()


def check_redirects():
    layer = cli.URL
    url = layer + "/query?f=json&where=1%3D0"
    canonical = layer + "/query/?where=1=0&f=json"
    body = (FIXTURES / "empty.json").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = body, "application/json", canonical
        assert cli.fetch_json(url) == EMPTY
        for final in (layer + "/query", layer + "/query?f=json", url.replace("1%3D0", "1%3D1"),
                      url.replace("/query", "/other"), url + "&where=1%3D1"):
            fetch.return_value = body, "application/json", final
            with unittest.TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_json(url)
        for bad in (b"", b"Maintenance", b'{"nextPage":2}'):
            fetch.return_value = bad, "application/json", url
            with unittest.TestCase().assertRaises(ValueError):
                cli.fetch_json(url)


def check_api_errors():
    from contextlib import redirect_stdout
    from io import StringIO

    def response(url, **options):
        body = {"error": {"code": status, "message": "Service error", "details": []}}
        return json.dumps(body).encode(), "application/json", url

    for status, expected in ((429, 4), (403, 4), (503, 5), (400, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response), redirect_stdout(StringIO()) as out:
            assert cli.main([*ARGS, "--json"]) == expected, out.getvalue()
        assert json.loads(out.getvalue())["error"]["code"] == expected


if __name__ == "__main__":
    check_api_errors()
    check_amenities()
    check_redirects()
    check_empty_results()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(ROOT))
