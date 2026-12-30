#!/usr/bin/env python3
"""Offline hostile cases for Hato Hone St John's fees."""
import json
import re
import subprocess
import sys

import cli
from smoke_test import ROOT, PAGES, fixtures, sample
from contract_test import run_contract_test


def tests():
    fixtures()
    assert cli.plain("Hawke’s Bāy – East") == cli.plain("Hawke's Bay-East")
    charges = sample("charges")
    assert "From 1 July 2024, the Part Charge will increase from $14 to $19." in charges["meta"]["conditions"]
    notice = PAGES["charges"]
    # A decimal point without a final full stop must not end the amount.
    changed = sample("charges", notice.replace("to $19.", "to $19.99"))
    assert changed["meta"]["skipped_count"] == 2
    assert all(r["amount_nzd"] != "19" for r in changed["results"])
    for bad in (notice.replace("$14", "$14.2.3"), notice.replace("to $19.", "to $19.5.")):
        assert sample("charges", bad)["error"]["code"] == 6
    extra_text = sample("charges", notice.replace("to $19.", "to $19. Unrelated text."))
    assert extra_text["meta"]["conditions"] == charges["meta"]["conditions"]
    extra = """<dt>Can a rest–home, or business get a Household Ambulance Membership? </dt>
    <dd><div><p>No. Residents in independent living can join.</p><p>Unrelated contact</p></div></dd>
    <dt>Does an Ambulance Membership guarantee me an ambulance?</dt>
    <dd><p>Not necessarily. Needs are assessed.</p><p>Unrelated procedures</p></dd>"""
    page = PAGES["membership"].replace("</html>", extra + "</html>")
    conditions = " ".join(sample("membership", page)["meta"]["conditions"])
    assert "Household Ambulance Membership? No." in conditions and "independent living" in conditions
    assert "guarantee me an ambulance? Not necessarily." in conditions and "Unrelated" not in conditions
    for opening, closing in [('<section style="display: none">', "</section>"),
                             ("<template>", "</template>"), ("<script>", "</script>")]:
        hidden = sample("membership", page.replace(extra, opening + extra + closing))
        assert hidden["meta"]["conditions"] == sample("membership")["meta"]["conditions"]
        notice = PAGES["charges"].replace("<p class=", opening + "<p class=").replace("</p>", "</p>" + closing, 1)
        assert sample("charges", notice)["error"]["code"] == 6
    hidden = sample("membership", page.replace("<p>No.", "<p hidden>No."))
    assert "independent living" not in " ".join(hidden["meta"]["conditions"]) and len(hidden["results"]) == 3
    for argv in ([], ["bill"], ["charges", "--page", "2"]):
        result = subprocess.run([sys.executable, cli.__file__, *argv, "--json"], capture_output=True, timeout=5)
        assert result.returncode == 2 and json.loads(result.stdout)["error"]["code"] == 2
    for mode, page in PAGES.items():
        assert sample(mode, final=cli.TERMS)["error"]["code"] == 6
        for bad in ("", "bot challenge", page[:-10], page.replace("2024", "2999"),
                    page.replace("Wairarapa", "Other"), page + '<a rel="next">',
                    page + '<a href="?page=2" rel="nofollow next">Next</a>', page.replace("<h1>", "<h1 hidden>")):
            assert sample(mode, bad)["error"]["code"] == 6
        for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="15"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            error = sample(mode, exc)["error"]
            assert error["code"] == code
            if exc.retry_after:
                assert error["retry_after"] == "15"
    p = PAGES["membership"]
    for bad in (p.replace("Prices include GST", ""), p.replace("Membership Type", "Age"),
                p.replace("October", "November", 1), p.replace("p.a.", "monthly"),
                p.replace("<tbody>", "<tbody hidden>")):
        assert sample("membership", bad)["error"]["code"] == 6
    row, = [r for r in re.findall("<tr>.*?</tr>", p) if "$37" in r]
    for replacement in ("", "<!--" + row + "-->", row.replace("$37", "$37 $38"),
                        row.replace("<td>$37 p.a.</td>", ""), row.replace("$37", "<del>$37</del>"),
                        row.replace("<tr>", "<tr hidden>"), row.replace("2 people", "4 people")):
        data = sample("membership", p.replace(row, replacement))
        assert [r["amount_nzd"] for r in data["results"]] == ["27", "47"]
        assert data["meta"]["partial"] and data["meta"]["total"] == 3
        assert "Joint" in data["meta"]["skipped"][0]
    assert sample("membership", p.replace(row, row * 2))["meta"]["skipped_count"] == 2
    p = PAGES["charges"]
    for bad in (p.replace("work visa", ""), p.replace("within 24 hours", "when"),
                p.replace("occurred in the past", ""), p.replace("Accident", "Other")):
        assert sample("charges", bad)["error"]["code"] == 6
    for change in (p.replace("$19<br", "$79<br", 1), p.replace("$89.00", ""),
                   p.replace("not eligible", "eligible"), p.replace("No charge", "TBC", 1),
                   p.replace("$19<br", "<s>$19</s><br", 1), p.replace("someone else calls", "")):
        m = sample("charges", change)["meta"]
        assert m["returned"] == 4 and m["partial"] and len(m["skipped"]) == 1


if __name__ == "__main__":
    tests()
    raise SystemExit(run_contract_test(ROOT))
