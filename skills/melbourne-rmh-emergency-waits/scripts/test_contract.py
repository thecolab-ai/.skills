#!/usr/bin/env python3
"""Exercise Melbourne dates, dashboard layout and access failures offline."""
from contextlib import redirect_stdout
from datetime import datetime
from io import StringIO
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, PAGE, fixture
from contract_test import run_contract_test


def run(page=PAGE, *, code=0, args=(), stamp="2026-12-20T02:20:00+00:00", final=cli.URL):
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    out = StringIO()
    with patch.object(cli, "now", return_value=datetime.fromisoformat(stamp)), redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    m = result["meta"]
    assert m["source_url"] == cli.URL and m["retrieved_at"].endswith("Z") and "000" in m["notice"]
    if code:
        assert not result["results"] and result["error"]["code"] == code
    else:
        assert m["returned"] == m["total"] == 1 and not m["partial"] and m["paging_complete"]
    return result


def check():
    fixture()
    run(code=6, final=cli.URL.rsplit("/", 1)[0])
    assert run(final=cli.URL + "/")["meta"]["latest_data"].endswith("+11:00")
    assert run(PAGE.replace(">10<", ">0<"))["results"][0]["patients_waiting"] == 0
    winter = PAGE.replace("December", "July").replace("1:15pm", "12:15am")
    assert run(winter, stamp="2026-07-19T14:16:00+00:00")["meta"]["latest_data"] == "2026-07-20T00:15:00+10:00"
    run(stamp="2026-12-20T02:45:00+00:00")
    assert "over 30 minutes" in run(stamp="2026-12-20T02:45:01+00:00")["meta"]["notice"]
    assert "latest_data" in run(code=6, stamp="2026-12-20T02:14:59+00:00")["meta"]
    for value in ("2:15am on 05 April 2026", "2:15am on 04 October 2026", "0:15am on 21 June 2026"):
        try:
            cli.local_stamp(cli.STAMP + value)
        except ValueError:
            pass
        else:
            raise AssertionError(value)
    for args in (("--page", "2"), ("other",), ("--hospital", "unknown")):
        run(code=2, args=args)
    for old, new in (("20 December", "31 February"), ("1:15pm", "1:65pm"), ("05 min", "99 min"),
                     ("01 hr", "06 hr"), ("03 hr", "03 days"), ("Patients waiting", "Patients treated"),
                     ("patient presentations.", "patient presentations. Dashboard offline."),
                     (">10<", '><span class="line-through">10</span><'),
                     (">10<", "><"), (">10<", ">-3<"), (">30<", ">1.0<"), (">10<", ">1&#xfffd;<"),
                     ("</html>", ""), ("</html>", '<a rel="next">2</a></html>'),
                     ("</html>", '<link rel="alternate Next" href="/2"></html>'),
                     ("<div><div", "<div hidden><div"), ("<div><div", '<div style="visibility:hidden"><div'),
                     ("01 hr", "<s>01</s> hr"), ("<p>Our wait", "<p>Delayed</p><p>Our wait")):
        run(PAGE.replace(old, new, 1), code=6)
    for page in ("", PAGE + PAGE, "<template>" + PAGE + "</template>"):
        run(page, code=6)
    with patch.object(cli, "ZoneInfo", side_effect=cli.ZoneInfoNotFoundError):
        run(code=3)
    run(cli.nzfetch.Blocked("403"), code=4)
    run(cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="30")
    assert run(limited, code=4)["error"]["retry_after"] == "30"


if __name__ == "__main__":
    check()
    raise SystemExit(run_contract_test(ROOT))
