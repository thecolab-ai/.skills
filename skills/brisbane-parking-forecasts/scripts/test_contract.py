#!/usr/bin/env python3
"""Test date safeguards, completeness and score interpretation."""
from copy import deepcopy
from datetime import date
import json

from smoke_test import ARGS, META, PAGE, ROOT, cli, fixture, fixtures
from contract_test import audit_skill


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    for zone in ("", "ABC", "123", "4000852'", "12345678"):
        fixture(args=["--zone", zone, *ARGS[2:]], code=2)
    for day, code in (("bad", 2), ("2026-12-23", 2), ("2027-02-29", 2), ("2027-01-08", 6),
                      ("2027-03-01", 6), ("2027-09-01", 2), ("2026-12-29", 2)):
        fixture(args=[*ARGS[:3], day], code=code)
    fixture(now=date(2026, 12, 10), code=6)
    fixture(meta={}, code=6)
    expired = deepcopy(META)
    expired["metas"]["custom"]["data-temporal-coverage-to-custom"] = "2026-12-20"
    fixture(meta=expired, code=6)
    altered = deepcopy(META)
    altered["fields"][-1]["description"] = "0-10"
    fixture(meta=altered, code=6)
    fixture(page=dict(total_count=0, results=[]), code=2)
    for bad in (None, {}, [], dict(PAGE, total_count=17), dict(PAGE, results=[]), dict(total_count=1, results=[{}])):
        fixture(page=bad, code=6)
    for patch in (dict(hour=30), dict(hour=8), dict(date="2027-01-15"), dict(mobile_zone="4000851"),
                  dict(occupancy_pred=True), dict(occupancy_pred=6), dict(occupancy_pred=None)):
        page = deepcopy(PAGE)
        page["results"][0].update(patch)
        data = fixture(page=page)
        m = data["meta"]
        assert m["partial"] and m["skipped_count"] == (2 if patch == dict(hour=8) else 1)
        assert m["returned"] + m["skipped_count"] == m["total"]
    for exc, code in ((cli.nzfetch.FetchError("timeout"), 5), (cli.nzfetch.Blocked("403"), 4),
                      (cli.nzfetch.RateLimited("429", retry_after="20"), 4)):
        assert fixture(page=exc, code=code)["error"].get("retry_after") == exc.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
