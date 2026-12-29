#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys

from smoke_test import FIXTURES, check_fixture, cli, datetime, invoke, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402


def programme_checks(page):
    card = page[page.index("<article"):page.index("</article>") + len("</article>")]
    other = card.replace("example", "other").replace("Example", "Other")
    args = ("--page", "2")
    with patch.object(cli, "fetch") as fetch:
        # Earlier programme layout with a numbered pager and no view wrapper.
        pager = page[page.index("<nav"):page.index("</nav>") + len("</nav>")]
        bare = "<html>" + card + pager + "</html>"
        fetch.return_value = bare
        code, result = invoke(*args)
        assert code == 0 and result["results"][0]["title"] == "Example & Co"
        fetch.return_value = bare.replace(pager, "")
        code, result = invoke()
        assert code == 0 and result["meta"]["paging_complete"]
        fetch.return_value = "<html><section>Other events" + card + "</section></html>"
        assert invoke()[0] == 6
        fetch.return_value = page.replace("production-company field--type-string field--label-hidden field--item",
                                          "production-company")
        code, result = invoke(*args, "--match", "ropu")
        assert code == 0 and result["results"][0]["production_company"] == "Rōpū’s Arts & Co presents"
        # An empty programme must not borrow a different section's show cards.
        content = '<div class="view-content">'
        for before in ("</div></section><section>", '</div><div class="view view-id-other">'):
            fetch.return_value = page.replace(content, before + content)
            assert invoke(*args)[0] == 6
        fetch.return_value = page.replace("page_shows", "page_shows_other")
        assert invoke(*args)[0] == 6
        single = page.replace("29 Dec 2026 - 24 Jun 2027 (2 performances)", "Tue 29 Dec 2026 11:00 am")
        fetch.return_value = "\n".join(line for line in single.splitlines() if "2027-06-24" not in line)
        assert invoke(*args)[0] == 0
        fetch.return_value = fetch.return_value.replace("Tue 29", "Sat 29")
        assert invoke(*args)[0] == 6
        for bad in (other.replace('href="/shows/other"', ""),
                    other.replace("about=", "data="),
                    other.replace("presents</div>", "presents"),
                    other.replace("29 Dec 2026", "28 Dec 2026"),
                    other.replace("24 Jun 2027", "25 Jun 2027"),
                    other.replace("Rōpū", "\ufffd"),
                    other.replace("</article>", "")):
            fetch.return_value = page.replace(card, bad + card)
            code, data = invoke(*args)
            assert code == 0 and [r["title"] for r in data["results"]] == ["Example & Co"]
            assert data["meta"]["skipped_count"] == 1
            assert data["meta"]["page_show_count"] == 1
            assert data["meta"]["skipped"] == ["card 1 (Other & Co)"]
            assert invoke(*args, "--match", "Other")[0] == 6
        fetch.return_value = page.replace(card, card + other.replace("<h4>", "<h3>"))
        assert invoke(*args)[1]["meta"]["skipped"] == ["card 2 (/shows/other)"]
        slot = '<div class="views-field views-field-rendered-entity">'
        broken = other.replace("<article ", "<div ")
        fetch.return_value = page.replace(card, slot + broken + "</div>" + slot + card + "</div>")
        code, data = invoke(*args)
        assert not code and data["meta"]["skipped"] == ["card 1 (Other & Co)"]
        fetch.return_value = page.replace(card, slot + card + other + "</div>")
        assert invoke(*args)[0] == 6
        fetch.reset_mock()
        assert invoke(*args, "--match", " ’— ")[0] == 2 and not fetch.called
        venue = '<div class="field--name-field-location field--item">St Luke’s Hall</div>'
        decorated = card.replace("Example &amp; Co", "Example – Wāhine").replace("</article>", venue + "</article>")
        other = other.replace("field--name-field-production-company", "other-field")
        fetch.return_value = page.replace(card, decorated + other)
        for term in ("Example-Wahine", "ropu's arts", "st lukes hall"):
            code, data = invoke(*args, "--match", term)
            assert code == 0 and data["meta"]["returned"] == 1
            row, = data["results"]
            assert row["production_company"] == "Rōpū’s Arts & Co presents"
            assert row["title"] == "Example – Wāhine" and row["venue"] == "St Luke’s Hall"
        assert invoke(*args)[1]["results"][1]["production_company"] is None
        out = io.StringIO()
        with redirect_stdout(out):
            assert cli.main([*args, "--match", "wahine"]) == 0
        assert "1 show |" in out.getvalue() and "Rōpū’s Arts & Co presents" in out.getvalue()
        code, data = invoke(*args, "--match", "absent")
        assert code == 0 and data["results"] == [] and data["meta"]["page_show_count"] == 2
        assert "latest_data" not in data["meta"] and data["meta"]["match"] == "absent"
        fetch.return_value = page.replace("view-id-what_s_on", "maintenance")
        assert invoke(*args, "--match", "absent")[0] == 6


if __name__ == "__main__":
    with patch.object(cli, "fetch", return_value=(FIXTURES / "show.html").read_text()), patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2027, 6, 25)
        assert "only past dates" in invoke("--page", "2")[1]["meta"]["warning"]
    page = (FIXTURES / "show.html").read_text()
    programme_checks(page)
    extra = page.replace("</nav>", "<a rel='next' href='?page=2'>Next</a></nav>")
    with patch.object(cli, "fetch", return_value=extra):
        assert invoke("--page", "2")[0] == 6
    wrong_link = page.replace('href="/shows/example"', 'href="/shows/another"')
    with patch.object(cli, "fetch", return_value=wrong_link):
        assert invoke("--page", "2")[0] == 6
    no_pager = page.split("<nav")[0] + "<a href='?page=1' rel='next'>Next</a></html>"
    with patch.object(cli, "fetch", return_value=no_pager):
        assert invoke()[0] == 6
    past_end = (FIXTURES / "past-end.html").read_text()
    with patch.object(cli, "fetch", return_value=past_end):
        assert invoke("--page", "7")[0] == 6
        assert invoke()[0] == 6
    blank = ('<section><div class="view view-what-s-on view-id-what_s_on view-display-id-page_shows">'
             "<h2>What's on</h2>" '<div class="view-content"></div></div></section></html>')
    with patch.object(cli, "fetch", return_value=blank):
        assert invoke()[0] == 6
    canonical = cli.SOURCE + "?field_show_categories_target_id=All&field_location_target_id=All&page=1"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (page.encode(), "text/html", canonical)
        assert invoke("--page", "2")[0] == 0
        fetch.return_value = (page.encode(), "text/html", cli.SOURCE)
        assert invoke("--page", "2")[0] == 6
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
