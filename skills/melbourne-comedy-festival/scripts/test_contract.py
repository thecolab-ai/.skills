#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from pathlib import Path
import sys

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

if __name__ == "__main__":
    check_fixture()
    from smoke_test import FILES, invoke, cli, patch
    page = (FILES / "events.html").read_text().replace("2027", "2024")
    start = page.index('<div class="special-offers__show ')
    empty_page = page[:start] + page[page.index("</section>", start):]
    with patch.object(cli.nzfetch, "fetch_text", return_value=empty_page):
        # The source prints no notice for an empty directory, so it could be a failed one.
        for asked in ((), ("--show", "example")):
            code, empty = invoke(*asked)
            assert code == 3 or (code == 6 and empty["results"] == [] and "does not say" in empty["error"]["message"])
    for old_text, new_text in (("</html>", "<a rel='next' href='?p=2'>2</a></html>"),
                               ("</main>", "</main><p>Unable to load shows. Please try again later.</p>"),
                               ('<main class="main">', '<main class="main"><div>')):
        assert old_text in empty_page
        with patch.object(cli.nzfetch, "fetch_text", return_value=empty_page.replace(old_text, new_text)):
            assert invoke()[0] in (3, 6), new_text
    unread = page.replace("View Available Dates", "View Dates", 1)
    with patch.object(cli.nzfetch, "fetch_text", return_value=unread):
        assert invoke("--search", "zzqxv")[0] in (3, 6)
    with patch.object(cli.nzfetch, "fetch_text", return_value=page):
        assert invoke("--search", "zzqxv")[0] in (3, 2)
        code, old = invoke("--search", "Énsemble")
        if code != 3:
            assert code == 0 and "Past festival" in old["meta"]["notice"]
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
