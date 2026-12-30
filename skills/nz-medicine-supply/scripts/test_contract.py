#!/usr/bin/env python3
"""Check notice completeness before local filtering."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, SAMPLE, fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 24, tzinfo=tz)


def invoke(code, args=(), page=PAGE, body=SAMPLE, index_url=cli.INDEX, api_url=cli.BASE + "/api/medicineindex/data/7967"):
    out = io.StringIO()
    if isinstance(page, str):
        page = (page.encode(), "text/html", index_url)
    if not isinstance(body, Exception):
        body = ((body if isinstance(body, str) else json.dumps(body)).encode(), "application/json", api_url)
    with redirect_stdout(out), patch.object(cli, "datetime", Clock), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[page, body]):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    import re
    blank = re.sub("Count&quot;:[123]", "Count&quot;:0", PAGE)
    body = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    empty = invoke(0, page=blank, body=body)
    assert empty["results"] == [] and "No notices listed" in empty["meta"]["notice"]
    invoke(2, ["--type", "missing"], page=blank, body=body)
    loaded = json.loads(SAMPLE)
    dose = invoke(0, ["--title", "500mg tablets", "--type", "Supply issue"])
    assert len(dose["results"]) == 1 and "Tranexamic" in dose["results"][0]["title"]
    invoke(2, ["--title", "5mcg"])
    invoke(2, ["--title", "0mg"])
    assert invoke(0, ["--title", "10 mg"], body=SAMPLE.replace("10 mg", "10mg"))["meta"]["returned"] == 1
    # Existing title substrings still work when a unit is only partly typed.
    compact = SAMPLE.replace("500 mg", "500mg")
    match, = invoke(0, ["--title", "500m"], body=compact)["results"]
    assert match["url"] == dose["results"][0]["url"] and "500mg" in match["title"]
    for larger in ("1,500mg", "1/500mg"):
        invoke(2, ["--title", "500mg"], body=SAMPLE.replace("500 mg", larger))
    invoke(6, page='<head><link rel="next" href="?page=2"></head>' + PAGE)
    # A bad sibling tag cannot erase evidence of a readable tag count mismatch.
    invoke(6, body=SAMPLE.replace("Hospital only", "Other"), page=PAGE.replace("Count&quot;:2", "Count&quot;:1"))
    for change in ({"LastUpdatedDate": "unknown"}, {"Type": None}, {"Link": "bad"}, {"ID": 0}):
        broken = json.loads(SAMPLE)
        broken["Data"]["Items"][1].update(change)
        partial = invoke(0, body=broken)
        m = partial["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and "Calcitriol" in m["skipped"][0]
        assert m["returned"] == 2 and m["total"] == 3 and m["latest_data"] == "2026-12-23"
        assert invoke(6, ["--title", "calcitriol"], body=broken)["meta"]["skipped"] == m["skipped"]
    broken["Data"]["Items"][1] = None
    assert "row 2" in invoke(0, body=broken)["meta"]["skipped"][0]
    stream = io.StringIO()
    with redirect_stdout(stream), patch.object(cli, "run", return_value=partial):
        assert cli.main([]) == 0
    assert "Supply issue 2" in stream.getvalue() and "Skipped | 1" in stream.getvalue()
    assert "Calcitriol" in stream.getvalue()
    invoke(6, body=broken, page=PAGE.replace("Count&quot;:2", "Count&quot;:1"))
    assert invoke(0, body=SAMPLE.replace("Hospital only", "Other"))["meta"]["skipped_count"] == 1
    duplicate = invoke(0, body=SAMPLE.replace("calcitrol", "tranexamic"))
    assert duplicate["meta"]["skipped_count"] == 2 and "Propofol" in duplicate["results"][0]["title"]
    invoke(6, body=dict(loaded, error="maintenance"))
    invoke(6, body={"Data": dict(loaded["Data"], next=2)})
    invoke(0, page=blank, body=body, index_url=cli.INDEX + "/")
    invoke(6, page=blank, body=body, api_url=cli.BASE + "/api/medicineindex/data/7968")
    invoke(6, page=blank, body=body, index_url=cli.BASE)
    invoke(6, page=blank, body=dict(body, error="maintenance"))
    invoke(6, page=blank.replace("{&quot;Root", "{&quot;error&quot;:true,&quot;Root"), body=body)
    for changed in (dict(Pages=0), dict(Pages=2), dict(Items=None), dict(next=2), dict(Total=1)):
        invoke(6, page=blank, body={"Data": dict(body["Data"], **changed)})
    invoke(6, page=blank, body="")
    invoke(6, page="<!--" + blank + "--></html>", body=body)
    assert invoke(0)["meta"]["returned"] == 3
    data = invoke(0, ["--title", "CALCITRIOL", "--type", "brand change"])
    assert data["meta"]["latest_data"] == "2026-12-21" and data["meta"]["returned"] == 1
    assert invoke(0, ["--type", "Supply issue"])["meta"]["returned"] == 2
    for args in (["--title", "no-such-item"], ["--type", "missing"], ["--title", " "], ["--page", "2"]):
        invoke(2, args)
    for old, new in (('"Pages": 1', '"Pages": 2'), ('"Total": 3', '"Total": 4'),
                     ("LastUpdatedDate", "other"), ("2026", "2029"), ("Brand change", "Supply issue")):
        invoke(6, ["--type", "Supply issue"], body=SAMPLE.replace(old, new))
    invoke(6, page="")
    invoke(6, body={"Data": {"Items": [], "Total": 0, "Pages": 1}})
    invoke(4, page=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, body=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    invoke(5, body=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
