#!/usr/bin/env python3
"""Offline ACT notices and malformed page checks."""
from contextlib import redirect_stdout
import io
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, feed=SAMPLE, failure=None):
    with patch.object(cli, "fetch_text", return_value=feed, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    empty = re.sub(r"<article .*?</article>", "", SAMPLE, flags=re.S).replace(">2</div>", ">0</div>")
    data = invoke(feed=empty)
    assert data["results"] == [] and "No notices listed" in data["meta"]["notice"]
    with patch.object(cli, "fetch_text", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "No notices listed" in out.getvalue() and cli.URL in out.getvalue()
    for message in ("Unable to load alerts", "<p>Unavailable</p>", "<article>Updated</article>"):
        invoke(feed=empty.replace('class="alerts">', 'class="alerts">' + message), expected=6)
    invoke(feed=SAMPLE.replace(">2</div>", ">0</div>"), expected=6)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(SAMPLE.encode(), "text/html", cli.URL + "/old")), \
            redirect_stdout(io.StringIO()):
        assert cli.main(["--json"]) == 6
    for control in ("<a rel = 'next'>More</a>", '<a href="?page=2">2</a>'):
        invoke(feed=empty.replace("</html>", control + "</html>"), expected=6)
    broken = empty.replace("</html>", "<a rel='next'>Next</a></html>")
    with patch.object(cli, "fetch_text", side_effect=[broken]), redirect_stdout(io.StringIO()):
        assert cli.main(["--json"]) == 6
    invoke(feed=empty.replace(">0</div>", ">1</div>"), expected=6)
    check_fixture()
    assert invoke("--place", "boat RAMP")["results"][0]["place"] == "Googong Foreshores"
    assert invoke("--place", "tidbinbilla")["meta"]["returned"] == 1
    dated = SAMPLE.replace("until 25 December", "until further notice")
    row, = invoke("--place", "until further notice", feed=dated)["results"]
    assert row["place"] == "Googong Foreshores"
    assert invoke("--place", "24 December 2026")["meta"]["returned"] == 1
    annotated = SAMPLE.replace("Googong Foreshores</a>", "Googong Foreshores</a> (1 alert)")
    assert invoke(feed=annotated)["results"][0]["place"] == "Googong Foreshores"
    invoke("--place", "1 alert", feed=annotated, expected=2)
    for old, new, label in [
            ("https://www.parks.act.gov.au", "broken", "Googong Foreshores"),
            ("https://www.parks.act.gov.au", "https://", "Googong Foreshores"),
            ("https://www.parks.act.gov.au", "https://bad&#xfffd;", "Googong Foreshores"),
            ("Googong Foreshores</a>", "Googong Foreshores", "Googong Foreshores"),
            ("Googong Foreshores</a>", "</a>", "place 1"),
            ("boat ramp", "boat \ufffd", "Googong Foreshores")]:
        damaged = SAMPLE.replace(old, new, 1)
        partial = invoke(feed=damaged)
        assert partial["meta"]["skipped"] == 1 and label + " item 1" in partial["meta"]["notice"]
        assert [r["place"] for r in partial["results"]] == ["Tidbinbilla Nature Reserve"]
        invoke("--place", "boat ramp", feed=damaged, expected=6)
    blank = re.sub("<li>.*?</li>", "<li></li>", SAMPLE, count=1, flags=re.S)
    meta = invoke("--place", "tidbinbilla", feed=blank)["meta"]
    assert meta["listed"] == 2 and meta["skipped"] == 1 and "Googong Foreshores" in meta["notice"]
    assert "Skipped 1" in invoke("--place", "boat ramp", feed=blank, expected=6)["error"]["message"]
    invoke(feed=re.sub("<li>.*?</li>", "<li></li>", SAMPLE, flags=re.S), expected=6)
    extra = SAMPLE.replace("</li>", "</li><li>Second notice</li>", 1)
    assert invoke(feed=extra)["meta"]["listed"] == 3
    assert invoke(feed=extra.replace(">2</div>", ">3</div>"))["meta"]["listed"] == 3
    discrepant = SAMPLE.replace(">2</div>", ">3</div>")
    assert "badge" in invoke(feed=discrepant)["meta"]["notice"]
    invoke("--place", "unknown", feed=discrepant, expected=6)
    invoke("--place", "unknown", expected=2)
    invoke("--place", " ", expected=2)
    for old, new in [("</li>", ""), ("</html>", ""),
                     ("alerts__item__right", "changed"), ("</html>", '<a rel="next"></a></html>')]:
        invoke(feed=SAMPLE.replace(old, new, 1), expected=6)
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    main()
