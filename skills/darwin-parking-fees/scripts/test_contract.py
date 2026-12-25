#!/usr/bin/env python3
"""Exercise table alignment, conditions, partial results and access errors."""
import json
from unittest.mock import patch

from smoke_test import ROOT, PAGES, cli, fixture, fixtures
from contract_test import audit_skill


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    report = audit_skill(ROOT)
    fixtures()
    for mode, page in PAGES.items():
        for bad in ("", page[:-10], page.replace("</td>", "", 1), page + '<a rel="next">', page + page,
                    page + "<a class='next' href='/2'>2</a>"):
            fixture(mode, page=bad, code=6)
        for args in (("--name", " "), ("--name", "Unlisted"), ("--page", "2")):
            fixture(mode, *args, code=2)
    for mode, field in (("on", "Zone A"), ("on", "apply at all times"), ("off", 'rowspan="7"'),
                        ("off", "does not cover re-entry"), ("off", "charged the full early bird rate"),
                        ("off", "Hours of Operation")):
        fixture(mode, page=PAGES[mode].replace(field, ""), code=6)
    for mode, field, name in (("on", "$2.00 per hour (Sat)", "Zone A"), ("on", "$10.00", "Zone C"),
                              ("off", "$9.00", "Dragonfly"), ("off", "2.35 meters", "West Lane"),
                              ("off", "McMinn St Car Park", "McMinn")):
        page = PAGES[mode].replace(field, "")
        m = fixture(mode, page=page)["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["returned"] + 1 == m["total"]
        assert fixture(mode, "--name", name, page=page, code=6)["meta"]["skipped"]
    missing = PAGES["off"].replace("<p>McMinn St Car Park</p>", "")
    m = fixture("off", page=missing)["meta"]
    assert m["partial"] and m["returned"] == 8
    assert m["advertised_total"] == 9 and m["count_mismatch"]
    assert fixture("off", "--name", "McMinn", page=missing, code=6)["meta"]["partial"]
    for changed in ("ten Off-Street", "8 Off-Street"):
        m = fixture("off", page=PAGES["off"].replace("nine Off-Street", changed))["meta"]
        assert m["partial"] and m["count_mismatch"]
    assert fixture("off", page=PAGES["off"].replace("two multi-storey", "3 multi-storey"))["meta"]["partial"]
    for exc, code in ((cli.nzfetch.FetchError("timeout"), 5), (cli.nzfetch.Blocked("403"), 4),
                      (cli.nzfetch.RateLimited("429", retry_after="20"), 4)):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            data = cli.lookup(["off-street"])
            assert data["error"]["code"] == code and data["error"].get("retry_after") == exc.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
