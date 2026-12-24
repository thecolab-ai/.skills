#!/usr/bin/env python3
"""Check adjacent boundaries, time bands and changed or inaccessible pages offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGES = {k: (ROOT / "tests/fixtures" / (k + ".html")).read_text(encoding="utf-8") for k in cli.SOURCES}
COUNTS = {"whangarei": [[1], [2]], "kapiti": [[2], [1]]}


def run(name, term, code=0, source=None):
    out = io.StringIO()
    page = PAGES.get(name) if source is None else source
    with patch.object(cli, "COUNTS", COUNTS), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as get:
        assert cli.main([name, term, "--json"]) == code
    data = json.loads(out.getvalue())
    meta = data["meta"]
    assert meta["source_url"] and meta["retrieved_at"].endswith("Z") and get.call_count <= 1
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert meta["paging_complete"] and meta["partial"] and "unknown" in meta["warning"]
        assert meta["returned"] == len(data["results"])
    return data


def checks():
    data = run("whangarei", "Test Road")
    a, b = data["results"]
    assert "off-leash" in a["section"] and "bans" in b["section"] and len(b["details"]) == 2
    assert data["meta"]["latest_data"] is None and "9:00am" in data["meta"]["context"][0]
    k = run("kapiti", "ora beach")
    assert k["meta"]["latest_data"] == "2025-07-01" and k["meta"]["returned"] == 2
    assert k["results"][0]["details"][0].startswith("no dogs")
    t = run("tauranga", "Omanu")
    assert t["meta"]["returned"] == 2 and t["meta"]["total"] == 4
    run("unknown", "example", 2)
    for term in ("", "ad", "missing"):
        run("kapiti", term, 2)
    for name, page in PAGES.items():
        for bad in ("", page[:-10], page.replace("</li>", "", 1), page + '<a rel="next">'):
            run(name, "example", 6, bad)
    for name, token in (("whangarei", "Coastal dog bans"), ("whangarei", "No dogs"),
                        ("kapiti", "10am–7pm"), ("kapiti", "unless otherwise signposted"),
                        ("tauranga", "9am-3pm"), ("tauranga", "December"), ("tauranga", "Disability assist dogs")):
        run(name, "example", 6, PAGES[name].replace(token, "changed"))
    run("kapiti", "example", 6, PAGES["kapiti"].replace("2025", "2099"))
    run("kapiti", "example", 4, cli.nzfetch.Blocked("403"))
    run("kapiti", "example", 5, cli.nzfetch.FetchError("timeout"))
    limit = cli.nzfetch.RateLimited("429", retry_after="60")
    assert run("kapiti", "example", 4, limit)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
