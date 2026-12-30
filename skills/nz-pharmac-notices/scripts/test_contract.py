#!/usr/bin/env python3
"""Exercise notice types, date labels, pagination and error responses offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures/notices.json"
EMPTY = json.loads(FIX.with_name("empty.json").read_text())


def check_fixtures():
    raw = FIX.read_text()

    def run(args=(), code=0, response=None):
        output = io.StringIO()

        def reply(url, **kwargs):
            if isinstance(response, Exception):
                raise response
            body = raw if response is None else json.dumps(response)
            return body.encode(), "application/json", url

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply), \
                redirect_stdout(output):
            actual = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        info = data["meta"]
        assert info["retrieved_at"].endswith("Z") and info["source_url"].startswith(cli.INDEX)
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        if info["total"]:
            assert info["returned"] == len(data["results"]) > 0
            assert info["latest_data"] == max(r["published"] for r in data["results"])
        return data

    data = run(["--type", "Consultation"])
    assert data["meta"]["latest_data"] == "2026-12-03" and data["meta"]["returned"] == 2
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == 2
    assert [r["closing_label"] for r in data["results"]] == ["Closed", "Closes 16 Apr"]
    assert data["results"][1]["published"] == "2026-11-11"
    last = json.loads(raw)
    last["Data"].update(Total=27, Pages=2)
    last["Data"]["Items"][0].update(ClosesOnDateTime="", Subjects=[])
    page = run(["--page", "2", "--keyword", "a & b"], response=last)
    assert page["results"][0]["closing_label"] is None and not page["results"][0]["subjects"]
    assert page["meta"]["page"] == 2 and not page["meta"]["paging_complete"]
    assert page["meta"]["source_url"].endswith("?keyword=a+%26+b&page=2")
    run(code=6, response=last)
    for args in (["--page", "0"], ["--page", "2"], ["--type", "all"], ["--keyword", "  "]):
        run(args, 2)
    ambiguous = b'{"Data":{"Items":[],"Total":25,"Total":0,"Pages":1}}'
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(ambiguous, "application/json", cli.INDEX + "?page=1")):
        assert cli.lookup([]).get("error", {}).get("code") == 6
    blank = run(response=EMPTY)
    run(code=6, response=dict(EMPTY, error="maintenance"))
    run(code=6, response={"message": "offline"})
    assert blank["results"] == [] and "listed" in blank["meta"]["note"]
    run(["--type", "RFP"], 6)
    # A bad date or repeated ID must not conceal a dropped filter.
    ignored = json.loads(raw)
    first, second = ignored["Data"]["Items"]
    second.update(ID=first["ID"], Type="Tender")
    run(["--type", "Consultation"], 6, response=ignored)
    second.update(Subjects=[], PublishDate="unknown")
    run(["--subject", "Medicines"], 6, response=ignored)
    damaged_summary = json.loads(raw)
    damaged_summary["Data"]["Items"][0]["Abstract"] = "Broken \ufffd text"
    kept = run(response=damaged_summary)["results"]
    assert len(kept) == 2 and kept[0]["abstract"] is None
    run(code=6, response=json.loads(raw.replace('"Pages": 1', '"Pages": 2')))
    run(code=6, response=json.loads(raw.replace("Subjects", "Topics")))
    for old, new in (("Subjects", "Topics"), ("03 December", "32 December"), ("18010", "18027"),
                     ("Consultation", "Other"), ("ClosesOnDateTime", "Closing"), ("news-and-resources", "foo")):
        result = run(response=json.loads(raw.replace(old, new, 1)))
        meta = result["meta"]
        assert meta["returned"] == 1 and meta["partial"] and meta["skipped_count"] == 1
        assert "18027" in meta["skipped"][0] and "Skipped 1" in meta["note"]
        assert meta["latest_data"] == ("2026-12-03" if old == "18010" else "2026-11-11")
    damaged = json.loads(raw)
    damaged["Data"]["Items"][0] = None
    assert run(response=damaged)["meta"]["skipped"] == ["item 1 (ID ?)"]
    damaged["Data"]["Items"][1] = None
    assert "Skipped 2" in run(code=6, response=damaged)["message"]
    original = run(["--keyword", "Practitioner’s Supply Order"])
    assert original["meta"]["source_url"].endswith("?keyword=Practitioner%E2%80%99s+Supply+Order&page=1")
    run(["--fold-keyword"], 2)
    for word in ("Māori – Practitioner’s", "MAORI-Practitioners"):
        result = run(["--subject", "Medicines", "--keyword", word, "--fold-keyword"])
        assert result["meta"]["source_url"].endswith("?subject=2&keyword=maori+practitioners&page=1")
    run(["--subject", "unknown"], 2)
    run(["--subject", "COVID-19"], 6)
    for name, label, number in (("COVID–19", "COVID-19", 4), ("Hospital devices", "Hospital devices", 1)):
        source = json.loads(raw.replace("Medicines", label))
        source["Data"]["Items"][0]["Abstract"] = "Example summary."
        result = run(["--subject", name, "--type", "consultation"], response=source)
        assert f"type=Consultation&subject={number}&page=1" in result["meta"]["source_url"]
        assert [r["abstract"] for r in result["results"]] == ["Example summary.", None]
        source["Data"]["Items"][0]["Subjects"] = []
        run(["--subject", name], 6, response=source)
    run(code=4, response=cli.nzfetch.Blocked("challenge"))
    run(code=5, response=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, response=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


def check_empty_listing():
    empty = EMPTY
    url = cli.INDEX + "/?page=1&keyword=zzqxvzxq"

    def invoke(source, options, final=url):
        output = io.StringIO()
        reply = json.dumps(source).encode(), "application/json", final
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(output):
            code = cli.main(['--keyword', 'zzqxvzxq'] + options)
        return code, output.getvalue()

    code, raw = invoke(empty, ["--json"])
    assert code == 0, raw
    data = json.loads(raw)
    assert data["results"] == [] and "No notices listed" in raw
    code, text = invoke(empty, [])
    assert code == 0 and "No notices listed" in text
    assert invoke(empty, ["--page", "2", "--json"], url.replace("page=1", "page=2"))[0] == 2
    for final in (cli.INDEX, cli.INDEX + "?page=1", url + "&keyword=other", url.replace("page=1", "page=2"),
                  url.replace("7924", "7925")):
        assert invoke(empty, ["--json"], final)[0] == 6
    assert invoke(empty, ["--type", "Tender", "--json"])[0] == 6
    cli.verify_url(cli.INDEX + "?keyword=a+%26+b&page=1", cli.INDEX + "/?page=1&keyword=a%20%26%20b")


if __name__ == "__main__":
    check_empty_listing()
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("pharmac_notices")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
