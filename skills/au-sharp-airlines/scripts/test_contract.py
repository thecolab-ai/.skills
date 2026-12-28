#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

if __name__ == "__main__":
    import cli
    from unittest.mock import patch
    from smoke_test import FIXTURES, invoke
    page = (FIXTURES / "timetable.html").read_bytes()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(page, "text/html", cli.URL)):
        clock.now.return_value = cli.datetime(2027, 1, 1)
        assert "expired" in invoke("--route", "meb-fls")[1]["meta"]["warning"]
        for query in ("FLS–MEB", "“Flīnders Island” — Essendon", "Melbourne to FLS", "MEB → FLS"):
            result, = invoke("--route", query)[1]["results"]
            assert result["route"] == "MEB-FLS" and len(result["flights"]) == 2
        assert invoke("--route", " ’ ")[0] == 2
    odd = page.replace(b"11:10", b"25:10").replace(
        b"Times can vary.", b'Essendon <span class="ci" aria-hidden="true">i</span> Times can vary.')
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(odd, "text/html", cli.URL)):
        code, data = invoke("--route", "FLS-MEB")
        assert code == 0 and data["meta"]["skipped_count"] == 1
        assert "SH999" in data["meta"]["skipped"][0] and "SH999" in data["meta"]["warning"]
        result, = data["results"]
        assert result["route_notes"] == "Essendon Times can vary."
        assert [f["flight"] for f in result["flights"]] == ["SH998"]
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main([]) == 0
        assert "Flights skipped (1)" in out.getvalue() and "SH999" in out.getvalue()
    for marker in (b'aria-label="Operates" aria-label="No"', b"""aria-label="Operates" aria-label='No'""",
                   b'class="ring" aria-label="Operates"'):
        conflicting = page.replace(b'aria-label="Operates"', marker, 1)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(conflicting, "text/html", cli.URL)):
            code, data = invoke()
            assert code == 0 and "SH999" in data["meta"]["skipped"][0]
    for link in (b'<a rel="nofollow next">More</a>', b'<a href="?q=1&amp;page=2">More</a>'):
        paged = page.replace(b"</html>", link + b"</html>")
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(paged, "text/html", cli.URL)):
            assert invoke()[0] == 6
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
