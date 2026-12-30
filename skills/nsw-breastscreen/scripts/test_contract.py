#!/usr/bin/env python3
"""Offline BreastScreen directory checks."""
from copy import deepcopy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, PAGE, fixture, check
from contract_test import run_contract_test


def tests():
    check()
    for name in ("", "T", "123", "Unknown"):
        assert fixture(name)["error"]["code"] == 2
    for changes in (dict(hits=[]), dict(totalMatching=3), dict(pageNumber=1), dict(pageSize=2),
                    dict(errorMessage="Problem"), dict(defaultResults={"booleanValue": False})):
        assert fixture(data=dict(SAMPLE, **changes))["error"]["code"] == 6
    assert fixture(page=PAGE[:-8])["error"]["code"] == 6
    assert not fixture(page=PAGE.replace("isEnabled", "disabled"))["meta"]["service_notices"]
    conflict = deepcopy(SAMPLE)
    other = deepcopy(conflict["hits"][0])
    other["metaData"]["address"]["stringValue"] = "Different address"
    conflict["hits"].append(other)
    conflict["totalMatching"] += 1
    doc = fixture(data=conflict)
    assert [r["service"] for r in doc["results"]] == ["Mobile Van"]
    assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 2
    assert [r["position"] for r in doc["meta"]["skipped"]] == [1, 3]
    assert all(r["name"] == "Testville" and "URL" in r["reason"] for r in doc["meta"]["skipped"])
    conflict["hits"].pop(1)
    conflict["totalMatching"] -= 1
    assert fixture(data=conflict)["error"]["code"] == 6
    for field in ("openingHours", "locationNote", "address", "wheelChairAccessible"):
        data = deepcopy(SAMPLE)
        del data["hits"][0]["metaData"][field]
        doc = fixture(data=data)
        assert doc["meta"]["partial"] and doc["meta"]["skipped"] == [dict(position=1, name="Testville")]
        assert len(doc["results"]) == 1 and fixture("unknown", data)["error"]["code"] == 6
    data = deepcopy(SAMPLE)
    data["hits"][0]["metaData"]["openingHours"]["stringValue"] = "<table><tr></tr></table>"
    assert fixture(data=data)["meta"]["skipped_count"] == 1

    def fake(url, **kwargs):
        assert url in (cli.API, cli.PAGE)
        return (PAGE if url == cli.PAGE else json.dumps(SAMPLE)).encode(), "", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fake):
        assert cli.lookup(["testville"])["meta"]["returned"] == 2
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            reply = cli.lookup(["Testville"])
        assert reply["error"]["code"] == code and not reply["results"]
        if exc.retry_after:
            assert reply["error"]["retry_after"] == "20"


def check_details():
    data = deepcopy(SAMPLE)
    hits = data["hits"]
    hits[0]["metaData"]["address"]["stringValue"] = "St John’s – Ōne Road NSW 2345"
    hits[1]["metaData"]["address"]["stringValue"] = "2345 South Road Testville 3456"
    assert fixture("3456", data)["results"][0]["service"] == "Mobile Van"
    detail = ('<html><link href="' + cli.BASE + hits[0]["url"] + '" rel="canonical" />'
              '<h1>Testville</h1><div class="header"><div class=\'text-2xl font-semibold\'>'
              " Disability and accessibility</div></div><div class='rich-text'>"
              "<div>Stairs</div><div>Lift at rear</div></div>"
              "<div><div class='text-2xl font-semibold'>Parking</div></div>"
              "<div class='rich-text'>Timed</div></html>")
    responses = [PAGE, json.dumps(data), detail]
    with patch.object(cli, "fetch", side_effect=responses):
        doc = cli.lookup(["2345", "--details"])
    assert len(doc["results"]) == 1
    assert "inconclusive" in doc["meta"]["warning"]
    assert doc["results"][0]["details"] == {"accessibility": "Stairs Lift at rear", "parking": "Timed"}
    out = io.StringIO()
    with patch.object(cli, "fetch", side_effect=responses), redirect_stdout(out):
        assert cli.main(["--address", "Johns-One", "--details"]) == 0
    assert "Accessibility Stairs Lift at rear" in out.getvalue()
    with patch.object(cli, "fetch", side_effect=responses + [detail]):
        doc = cli.lookup(["Testville", "--details"])
    assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
    assert doc["meta"]["skipped"][0]["url"].endswith(hits[1]["url"])
    assert "details" not in doc["results"][1]
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    with patch.object(cli, "fetch", side_effect=responses + [missing]):
        doc = cli.lookup(["Testville", "--details"])
    assert doc["meta"]["partial"] and doc["meta"]["skipped"][0]["url"].endswith(hits[1]["url"])
    assert doc["results"][0]["details"]["parking"] == "Timed" and len(doc["results"]) == 2
    with patch.object(cli, "fetch", side_effect=responses + [cli.nzfetch.RateLimited("429", retry_after="15")]):
        assert cli.lookup(["Testville", "--details"])["error"]["retry_after"] == "15"
    # A changed access panel must not be hidden by a valid parking panel.
    broken = detail.replace("class='rich-text'", "class='changed'", 1)
    with patch.object(cli, "fetch", side_effect=responses[:2] + [broken]):
        assert cli.lookup(["2345", "--details"])["error"]["code"] == 6
    for bad in (detail.replace("Testville", "Other"), detail.replace("</html>", ""), "<html>Down</html>"):
        with patch.object(cli, "fetch", side_effect=responses[:2] + [bad]):
            assert cli.lookup(["2345", "--details"])["error"]["code"] == 6
    for n in range(2):
        hits.append(dict(hits[0], url=hits[0]["url"].rstrip("/") + str(n) + "/"))
    data["totalMatching"] = 4
    with patch.object(cli, "fetch", side_effect=[PAGE, json.dumps(data)]):
        assert "three" in cli.lookup(["Testville", "--details"])["error"]["message"]


def check_empty():
    for changes in (dict(hits=[], totalMatching=0), dict(term="unexpected"), dict(pageNumber=False),
                    dict(nextPage=1), dict(filters=[{"items": [{"selected": True}]}]),
                    dict(scope="regional"), dict(interactedWithMap=True),
                    dict(errors=["unavailable"]), dict(filters=[{"items": [{"selected": None}]}])):
        assert fixture(data=dict(SAMPLE, **changes))["error"]["code"] == 6


def check_redirects():
    url = cli.API
    body = json.dumps(SAMPLE).encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", url + "/")):
        assert cli.fetch(url) == body.decode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", cli.BASE + "/")):
        try:
            cli.fetch(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Unexpected redirect accepted")


if __name__ == "__main__":
    check_details()
    check_redirects()
    check_empty()
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    tests()
    print("[PASS] notices, local search, incomplete directories and outages")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
