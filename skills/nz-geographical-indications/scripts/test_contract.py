#!/usr/bin/env python3
"""Check domestic filters, links and registration dates offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    fixtures = ROOT / "tests/fixtures"
    page = (fixtures / "register.html").read_text(encoding="utf-8")
    detail = (fixtures / "profile.html").read_text(encoding="utf-8")

    def run(args=(), code=0, source=page, profile=detail, skipped=None):
        output = io.StringIO()
        with patch.object(cli, "MINIMUM_ENTRIES", 2), patch.object(cli, "ENDURING_COUNT", 1), \
                patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)), \
                patch.object(cli, "fetch_text", side_effect=[source, profile]), redirect_stdout(output):
            actual = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        info = data["meta"]
        assert info["source_url"] == cli.SOURCE and info["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert info["total"] == len(data["results"]) and info["listed"] == source.count("<article ")
        assert info["paging_complete"] and info["latest_data"] is None
        assert info["partial"] == bool(skipped)
        assert info["skipped_count"] == len(info["skipped"]) == len(skipped or [])
        assert [s["name"] for s in info["skipped"]] == (skipped or [])
        if profile == detail.replace("2033", "2024"):
            assert "has passed" in info["note"]
        return data["results"]

    wine, enduring = run()
    assert run(["--search", "EXAMPLE"]) == [wine]
    assert run(["--kind", "enduring"]) == [enduring]
    assert run(["--ip", "9002"], profile=AssertionError()) == [enduring]
    ip = ["--ip", "9001"]
    assert run(ip) == [dict(wine, submitted="2023-01-01", filed="2023-01-02",
                            accepted="2023-04-15", renewal_due="2033-01-02")]
    for args in (["--kind", "new"], ["--ip", "888"], ["--search", " "],
                 ["--search", "missing"], ["--ip", "../"], [*ip, "--kind", "enduring"]):
        run(args, 2)
    assert wine["local_count"] is None
    local_page = page.replace("</article>", '<div class="item-message">Has 1 local Geographical '
                              'Indication within it.</div></article>', 1)
    local_detail = detail.replace("</html>", '<ul class="block-gi-register-indicators-list">'
                                  '<li><a href="/get-ip/geographical-indications/register/sub/">'
                                  'Sub &amp; Area</a></li></ul></html>')
    assert run(source=local_page)[0]["local_count"] == 1
    assert run(ip, source=local_page, profile=local_detail)[0]["local_indications"] == ["Sub & Area"]
    run(ip, 6, source=local_page)
    run(ip, 6, source=local_page.replace("Has 1", "Has 2"), profile=local_detail)
    for old, new in (("2023", "2099"), ("sample/", "../"), ("Wine", "Other"),
                     ("IP Number:", "No number:"), ("Example", "Ex�ample")):
        damaged = page.replace(old, new, 1)
        assert run(source=damaged, skipped=["Sample"]) == [enduring]
        run(ip, 6, source=damaged)
    assert run(source=page.replace(">Enduring<", ">Unclear<"), skipped=["Test Island"]) == [wine]
    duplicate = page[page.index("<article "):page.index("</article>") + len("</article>")]
    duplicate = duplicate.replace('data-sort="1"', 'data-sort="3"').replace("Sample", "Copy")
    assert run(source=page.replace("</section>", duplicate + "</section>"),
               skipped=["Sample", "Copy"]) == [enduring]
    for damaged in (duplicate.replace("sample/", "copy/"), duplicate.replace("9001", "9003")):
        mixed = page.replace("</section>", damaged.replace("2023", "2099") + "</section>")
        run(ip, 6, source=mixed)
        assert run(source=mixed, skipped=["Sample", "Copy"]) == [enduring]
    run(ip, 6, source=local_page, profile=local_detail.replace("</ul>", "<li>Missing link</li></ul>"))
    run(code=6, source=page.replace("</html>", "<a rel='next'>Next</a></html>"))
    run(code=6, source=page.replace("2023", "2099"))
    for old, new in (("</html>", ""), ('value="nz"', 'value="overseas"'), ("9001", "9002"),
                     ('data-sort="2"', 'data-sort="1"'), ("</html>", '<a rel="next">Next</a></html>')):
        run(code=6, source=page.replace(old, new, 1))
    assert run(ip, profile=detail.replace("2033", "2024"))[0]["renewal_due"] == "2024-01-02"
    for old, new in (("9001", "9003"), ("Example", "Another"), ("2033", "2022"),
                     ("Renewal due", "Changed"), ("10 May", "11 May"), ("Registered", "Expired")):
        run(ip, 6, profile=detail.replace(old, new, 1))
    run(code=6, source="")
    run(code=4, source=cli.nzfetch.Blocked("challenge"))
    run(ip, 5, profile=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, source=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

def check_redirects():
    url = cli.SOURCE
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', "", url.replace("/?", "?"))):
        assert cli.fetch_text(url, allowed_hosts={cli.HOST}, timeout=15) == '{}'
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', "", url.split("?")[0])):
        error = cli.lookup([])["error"]
        assert error["code"] == 6 and "Redirect" in error["message"]


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("iponz_register")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
