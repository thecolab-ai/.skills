#!/usr/bin/env python3
"""Check partial results, changed costs, unsupported input and failed requests offline."""
import io
from contextlib import redirect_stdout
import json
import subprocess
import sys
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, fixtures, sample
from contract_test import run_contract_test


class LegacyDatetime(cli.datetime):
    """Emulate Python 3.10's requirement for a colon in a UTC offset."""

    @classmethod
    def fromisoformat(cls, value):
        if value[-3] != ":":
            raise ValueError("compact offset unavailable on Python 3.10")
        return super().fromisoformat(value)


def tests():
    fixtures()
    assert sample("--stage", "“Fīrst–Year”")["results"] == sample("--stage", "first-year")["results"]
    assert sample("--stage", "fifth year")["results"][0]["average"]
    shifts = ["6:00am to 2:00pm", "2:00pm to 10:00pm", "10:00pm to 6:00am"]
    extra = ("<h4>There are usually three shifts</h4><ul>" + "".join(f"<li>{t}</li>" for t in shifts)
             + "</ul><p>Police Officers typically accrue test paid leave including public holidays.</p>")
    page = PAGE.replace("</html>", extra + "</html>")
    m = sample(page=page)["meta"]
    assert m["usual_officer_shifts"] == shifts and "including public holidays" in m["officer_leave_note"]
    assert "officer_leave_note" not in sample(page=page.replace("public holidays", ""))["meta"]
    assert "usual_officer_shifts" not in sample(page=page.replace("6:00am", "6:88am"))["meta"]
    # Conflicting or damaged optional benefits cannot establish the usual terms.
    conflict = extra.replace("6:00am", "7:00am").replace("test paid", "other paid")
    ambiguous = sample(page=page.replace("</html>", conflict + "</html>"))
    assert ambiguous["results"] == sample()["results"]
    assert "usual_officer_shifts" not in ambiguous["meta"]
    assert "officer_leave_note" not in ambiguous["meta"]
    assert "officer_leave_note" not in sample(page=page.replace("test paid", "4� days paid"))["meta"]
    extra_shift = page.replace("</ul>", '<li class="extra">Other shifts</li></ul>')
    assert "usual_officer_shifts" not in sample(page=extra_shift)["meta"]
    assert sample(page="<!--" + PAGE + "-->")["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL + "/other")):
        assert cli.lookup([])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Usual officer shifts" in out.getvalue() and "including public holidays" in out.getvalue()
    with patch.object(cli, "datetime", LegacyDatetime):
        assert cli.modified(PAGE) == "2026-04-04T10:00:00+13:00"
        assert cli.modified(PAGE.replace("+1300", "+13:00")) == "2026-04-04T10:00:00+13:00"
    for arg in ("", "officer", "graduate", "second-year"):
        assert sample("--stage", arg)["error"]["code"] == 2
    proc = subprocess.run([sys.executable, cli.__file__, "--page", "2", "--json"],
                          capture_output=True, timeout=5)
    assert proc.returncode == 2 and json.loads(proc.stdout)["error"]["code"] == 2
    for bad in ("", "challenge", PAGE[:-9], PAGE.replace("+1300", ""), PAGE.replace("2026", "2099"),
                PAGE.replace("WebPage", "Article"), PAGE.replace("/3<", "/4<"),
                PAGE.replace("Insurance subsidy", "Benefits")):
        assert sample(page=bad)["error"]["code"] == 6
    for old, new in (("67,400", "68,400"), ("60,000", "60.00"), ("first year", "sixth year"),
                     ("10%", ""), ("is additional", "is included"), ("slide 2", "slide x"),
                     ("PCT payment", "Other"), ("2/3", "3/3")):
        page = PAGE.replace(old, new, 1)
        result = sample(page=page)
        assert [r["stage"] for r in result["results"]] == ["training", "fifth-year"], old
        assert result["meta"]["partial"] and result["meta"]["skipped"] == ["first-year"]
        assert sample("--stage", "first-year", page=page)["error"]["code"] == 6
    incomplete = PAGE[:PAGE.rindex("<article")] + "</html>"
    assert sample(page=incomplete)["meta"]["skipped"] == ["fifth-year"]
    for offset in ("+1360", "+13:99", "-12:61", "+2500", "+12:30:70"):
        assert sample(page=PAGE.replace("+1300", offset))["error"]["code"] == 6, offset
    assert sample(page=PAGE.replace("+1300", "+13:00"))["meta"]["latest_data"].endswith("+13:00")
    old = sample(page=PAGE.replace("2026", "2020"))
    assert old["meta"]["latest_data"].startswith("2020") and old["meta"]["pay_effective_date"] is None
    assert "unknown" in old["meta"]["notice"]
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            failure = cli.lookup([])
            assert failure["error"]["code"] == code and not failure["results"]
            if exc.retry_after:
                assert failure["error"]["retry_after"] == "20"


if __name__ == "__main__":
    tests()
    raise SystemExit(run_contract_test(ROOT))
