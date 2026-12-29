#!/usr/bin/env python3
"""Verify month, scope, units, commercial-only prices and failures."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, check_fixture


class Reply(io.BytesIO):
    def __init__(self, body, url, status=200):
        super().__init__(body)
        self.url = url
        self.status = status
        self.headers = {}

    def geturl(self):
        return self.url


def cases():
    check_fixture()

    def call(args=(), month=SAMPLE["month"]):
        def respond(request, timeout):
            if isinstance(month, Exception):
                raise month
            return Reply(json.dumps(month).encode(), request.full_url)

        with patch.object(cli, "build_opener") as opener:
            opener.return_value.open.side_effect = respond
            return cli.request(list(args or ["Murray"]))

    with patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        data = call(["11904", "--zone", "10", "--market", "entitlement"])
        row, = data["results"]
        assert row["vwap_aud"] == "6000" and row["price_unit"] == "AUD/share"
        assert data["meta"]["total"] == 5 and data["meta"]["paging_complete"]
        args = ["Murray", "--month", "2026-11"]
        clock.now.return_value = datetime(2027, 1, 1)
        assert call(args)["meta"]["historical"]
        clock.now.return_value = datetime(2026, 11, 25)
        assert call(args)["meta"]["partial_month"]
        for extra in (["--market", "permanent"], ["--page", "2"], ["--zone", "1"],
                      ["--month", "2026-12"], ["--month", "2026-99"]):
            assert call(args + extra)["error"]["code"] == 2
        for term in ("namoi", "not here", " "):
            assert call([term])["error"]["code"] == 2
        only = deepcopy(SAMPLE["month"])
        only["water_sources"][0]["resources"].pop(0)
        miss = call(args + ["--market", "allocation"], only)["error"]
        assert miss["code"] == 2 and "Entitlement / 11" in miss["message"] and "2026-11" in miss["message"]
        assert cli.resolve("Macquarie & Cudgegong") == 11984
        found = call(["Mūrray", "--month", "2026–11", "--zone", "‘11 — Below Barmah Choke’"])
        assert len(found["results"]) == 3 and found["results"][0]["zero_dollar_trades"] == 15
        assert found["results"][0]["zero_dollar_volume"] == 17302.4
        assert found["results"][1]["zero_dollar_volume"] is None
        assert call(args + ["--zone", "’"])["error"]["code"] == 2
        duplicate = deepcopy(SAMPLE["month"])
        items = duplicate["water_sources"][0]["resources"][0]["resources"]
        items.append(dict(items[0], average_price=None))
        assert call(args, duplicate).get("error", {}).get("code") == 6
        items[-1] = dict(items[0], trading_zone="11 — Below Barmah Choke")
        assert call(args, duplicate).get("error", {}).get("code") == 6
        extra = deepcopy(SAMPLE["month"])
        extra["water_sources"][0]["resources"][0]["resources"][0].update(irrigation_trades=2, irrigation_volume=0)
        row = call(args, extra)["results"][0]
        assert row["irrigation_trades"] == 2 and row["irrigation_volume"] == 0
        assert row["commercial_trades"] == 45 and row["commercial_quantity"] == 9781.6
        with patch.object(cli, "fetch", return_value=extra["water_sources"][0]), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0
        assert "Zero-dollar trades 15 volume 17302.4 ML" in out.getvalue()
        assert "Irrigation trades 2 volume 0 ML" in out.getvalue()
        for key, value in (("average_price", None), ("average_price", float("nan")), ("volume_unit", "GL"),
                           ("price_unit", "USD"), ("valid_trades", -1), ("zero_dollar_trades", False),
                           ("irrigation_volume", -5), ("trading_zone", " "), ("date", None), ("date", "2026-10-01"),
                           ("trading_zone", "10 – Above Barmah Choke")):
            bad = deepcopy(SAMPLE["month"])
            bad["water_sources"][0]["resources"][0]["resources"][0][key] = value
            result = call(args, bad)
            if key in ("zero_dollar_trades", "irrigation_volume"):
                assert len(result["results"]) == 5 and result["meta"]["partial"]
                assert key in result["meta"]["note"] and "473378" in result["meta"]["note"]
                row, = call(args + ["--zone", "11", "--market", "allocation"], bad)["results"]
                assert row[key] is None and row["vwap_aud"] == "300.7576"
                assert row["commercial_trades"] == 45 and row["zero_dollar_volume"] == 17302.4
                continue
            if value in ("2026-10-01", "10 – Above Barmah Choke"):
                assert result["error"]["code"] == 6
                continue
            assert len(result["results"]) == 4 and result["meta"]["partial"]
            assert result["meta"]["total"] == 5 and result["meta"]["skipped_count"] == 1
            assert "473378" in result["meta"]["skipped"][0] and "Allocation" in result["meta"]["note"]
            assert call(args + ["--zone", "11", "--market", "allocation"], bad)["error"]["code"] == 6
        bad = deepcopy(SAMPLE["month"])
        bad["water_sources"][0]["resources"][0]["resources"][0].update(average_price=0, volume=0, valid_trades=0)
        assert call(args, bad)["results"][0]["vwap_aud"] is None
        assert call(["Lachlan", "--month", "2026-11"])["error"]["code"] == 6
        for bad in ({}, {"water_sources": []}, dict(SAMPLE["month"], next_page=2)):
            assert call(args, bad)["error"]["code"] == 6
        for error, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                            (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            data = call(args, error)
            assert data["error"]["code"] == code and not data["results"]
            if error.retry_after:
                assert data["error"]["retry_after"] == "45"
        for status, code in ((403, 4), (429, 4), (504, 5)):
            failure = cli.HTTPError(cli.BASE, status, "Unavailable", {"Retry-After": "45"}, None)
            error = call(args, failure)["error"]
            assert error["code"] == code and error["retry_after"] == "45"


def check_empty():
    fixture = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    url = fixture["url"]
    args = ["15324", "--month", "2026-11"]
    for flags in (["--json"], []):
        with patch.object(cli, "build_opener") as opener, redirect_stdout(io.StringIO()) as out:
            opener.return_value.open.return_value = Reply(fixture["body"].encode(), url, fixture["status"])
            assert cli.main(args + flags) == 0
            assert opener.return_value.open.call_args.args[0].full_url == url
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"] == url
        assert "No trades listed" in text

    def result(reply):
        with patch.object(cli, "build_opener") as opener:
            opener.return_value.open.return_value = reply
            return cli.request(args)

    reordered = url.split("?")[0] + "/?endDate=2026-11&startDate=2026-11"
    redirected = result(Reply(b"", reordered, 204))
    assert "error" not in redirected and redirected["results"] == []
    retry = Reply(b"", url, 204)
    retry.headers["Retry-After"] = "45"
    error = result(retry)["error"]
    assert error["code"] == 6 and error["retry_after"] == "45"
    assert result(Reply(b"maintenance", url, 204))["error"]["code"] == 6
    for wrong in (url.split("?")[0], url.split("&")[0], url.replace("15324", "11904"),
                  url.replace("2026-11", "2026-10"), url + "&startDate=2026-11"):
        assert result(Reply(b"", wrong, 204))["error"]["code"] == 6
    for bad in (b"", b"maintenance", b'{"water_sources":[null]}'):
        assert result(Reply(bad, url))["error"]["code"] == 6

    def murray(data, *filters):
        with patch.object(cli, "build_opener") as opener:
            opener.return_value.open.return_value = Reply(json.dumps(data).encode(), url.replace("15324", "11904"))
            return cli.request(["Murray", "--month", "2026-11", *filters])

    data = deepcopy(SAMPLE["month"])
    groups = data["water_sources"][0]["resources"]
    groups[0]["resources"] = []
    kept = murray(data)
    assert len(kept["results"]) == 3 and kept["meta"]["partial"]
    assert "Allocation" in kept["meta"]["note"]
    assert murray(data, "--market", "entitlement")["results"] == kept["results"]
    assert murray(data, "--market", "allocation")["error"]["code"] == 6
    del groups[0]["resources"]
    assert murray(data)["error"]["code"] == 6
    for group in groups:
        group["resources"] = []
    assert murray(data)["error"]["code"] == 6
    groups.clear()
    assert murray(data)["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
