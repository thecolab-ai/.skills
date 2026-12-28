#!/usr/bin/env python3
"""Verify quote semantics and sale metadata offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, check_fixture
from contract_test import audit_skill


def run(expected, replies, *args):
    with patch.object(cli, "fetch_text", side_effect=replies), redirect_stdout(io.StringIO()) as stream:
        assert cli.main([*args, "--json"]) == expected
    data = json.loads(stream.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert not data["results"] and data["error"]["code"] == expected
    return data


def cases():
    url = cli.URL
    for final, code in ((url.rstrip("/") + "/", 0), (url.rstrip("/") + "/maintenance", 6)):
        reply = PAGE.encode(), "text/html", final
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
            data = cli.lookup([])
        assert data.get("error", {}).get("code", 0) == code
    paged = PAGE.replace("</html>", '<link rel = "nofollow next" href="?page=2"></html>')
    run(6, [paged])
    check_fixture()
    import re
    blank = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", PAGE, flags=re.S)
    run(6, ["<!--" + blank + "-->"])
    none = run(0, [blank])
    assert not none["results"] and "No indicators listed" in none["meta"]["note"]
    assert none["meta"]["sale"] == "S01/21"
    run(6, [blank.replace("</html>", "Temporarily unavailable</html>")])
    run(6, [PAGE.replace("</tbody>", "Unable to load remaining indicators</tbody>")])
    run(6, [blank.replace("<tbody>", "<tbody>Unable to load")])
    run(6, [blank.replace("</html>", "<a rel='next'>Next</a></html>")])
    data = run(0, [PAGE], "--indicator", "mci")
    assert data["results"][0]["price"] == 703 and data["meta"]["passed_in_percent"] == "3.00"
    assert run(0, [PAGE], "--indicator", "21")["results"][0]["last_year"] is None
    for grade in ("18–mīcron", "18.0", "18µm", "18 microns", "18.00 um"):
        assert run(0, [PAGE], "--indicator", grade)["results"][0]["indicator"] == "18"
    assert run(0, [PAGE], "--indicator", "“MCĪ”")["results"] == data["results"]
    run(2, [PAGE], "--indicator", "18.1")
    run(2, [PAGE], "--indicator", "-18")
    for bad_grade in ("“−18”", "&minus;18", "18-", "1'8"):
        run(2, [PAGE], "--indicator", bad_grade)
    with patch.object(cli, "fetch_text", return_value=PAGE.replace("-3", "+3")), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped 1" in out.getvalue() and "MCI" in out.getvalue() and "3 of 4" in out.getvalue()
    run(2, [PAGE], "--indicator", "unknown")
    run(6, [PAGE + "Temporarily unavailable"])
    for old, new, label in (("1,002", "100", "NRI"), ("&mdash;", "", "21"),
                            ("&nbsp;", "0", "21"), ("-3", "+3", "MCI"),
                            ("<td>18</td>", "<td>odd</td>", "odd")):
        broken = PAGE.replace(old, new, 1)
        good = run(0, [broken])
        assert len(good["results"]) == 3 and good["meta"]["total"] == 4
        assert good["meta"]["skipped"] == 1 and good["meta"]["skipped_names"] == [label]
        assert "Skipped 1" in good["meta"]["note"]
        run(6, [broken], "--indicator", label)
        assert run(0, [broken], "--indicator", "18" if label != "odd" else "21")["meta"]["returned"] == 1
    run(6, [PAGE.replace("18</td>", "21.0</td>")])
    run(2, [], "--page", "2")
    run(6, [""])
    for old, new in (("Latest Sale", "Prior"), ("Last sale", "Last month"), ("MCI", "NRI"), ("1,234", "12,34"),
                     ("06/07/2021", "06/07/2999"), ("</html>", ""), ("AWEX", "unknown"),
                     ("3.00%", "103.00%"), ("<table>", '<a rel="next"><table>')):
        assert old in PAGE
        run(6, [PAGE.replace(old, new, 1)])
    run(4, [cli.nzfetch.Blocked("blocked")])
    run(5, [cli.nzfetch.FetchError("unavailable")])
    rate = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, [rate])["error"]["retry_after"] == "60"


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    print(json.dumps(audit))
    raise SystemExit(0 if audit["ok"] else 1)
