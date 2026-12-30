#!/usr/bin/env python3
"""Offline CLI contract and fee table tests."""
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import FIXTURES, check_fixtures
from contract_test import run_contract_test


def check_redirects():
    url = cli.SOURCES["marlborough"][1]
    equivalent = url + "/"
    body = (FIXTURES / "marlborough.html").read_text()
    for final, code in ((equivalent, 0), (cli.SOURCES["mackenzie"][1], 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", final)):
            data = cli.lookup(["marlborough"])
            assert data.get("error", {}).get("code", 0) == code
            assert bool(data["results"]) == (code == 0)


def council_checks():
    from smoke_test import invoke
    for alias, key in (("“Fār–North”", "far-north"), ("Far North", "far-north"),
                       ("FNDC", "far-north"), ("Mackenzie District Council", "mackenzie"),
                       ("MĀRLBOROUGH", "marlborough"), ("Marlborough District Council", "marlborough")):
        page = (FIXTURES / (key + ".html")).read_text()
        assert invoke(alias, page)["meta"]["source_url"] == cli.SOURCES[key][1]
    invoke("MDC", "", 2)  # Ambiguous district initials
    page = (FIXTURES / "far-north.html").read_text()
    payment = "The payment transaction is completed when you lodge this application."
    with_timing = page.replace("</p>", "</p><p>" + payment + "</p>", 1)
    note = invoke("far-north", with_timing)["meta"]["conditions"]
    assert "Visa" in note and "Mastercard" in note and "lodgement" in note
    assert "lodgement" not in invoke("far-north", page)["meta"]["conditions"]
    deleted = with_timing.replace(payment, "<del>" + payment + "</del>")
    assert "lodgement" not in invoke("far-north", deleted)["meta"]["conditions"]
    for wrapper in ("<!--{}-->", "<template>{}</template>", "<script>{}</script>"):
        hidden = with_timing.replace(f"<p>{payment}</p>", wrapper.format(f"<p>{payment}</p>"))
        assert "lodgement" not in invoke("far-north", hidden)["meta"]["conditions"], wrapper
    page = (FIXTURES / "marlborough.html").read_text()
    rule = ("If your RAPID number plate has been lost, stolen, or damaged, you can request "
            "a replacement by completing the RAPID Number Application Form.")
    commented = page.replace("</html>", f"<!--<p>{rule}</p>--></html>")
    assert "lost, stolen or damaged" not in invoke("marlborough", commented)["meta"]["conditions"]
    for paragraph, expected in ((rule, True), ("<s>" + rule + "</s>", False), ("", False)):
        data = invoke("marlborough", page.replace("</html>", f"<p>{paragraph}</p></html>"))
        assert ("lost, stolen or damaged" in data["meta"]["conditions"]) == expected


if __name__ == "__main__":
    council_checks()
    check_redirects()
    page = (FIXTURES / "marlborough.html").read_text()
    paged = page.replace("</html>", "<a rel='nofollow next' href='?start=25'>Next</a></html>")
    with patch.object(cli, "fetch_text", return_value=paged):
        assert cli.lookup(["marlborough"]).get("error", {}).get("code") == 6
    refusal = cli.nzfetch.FetchError("HTTP 405")
    refusal.status = 405
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=refusal):
        assert cli.lookup(["marlborough"])["error"]["code"] == 4
    check_fixtures()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
