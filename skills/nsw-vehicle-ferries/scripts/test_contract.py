#!/usr/bin/env python3
"""Offline vehicle ferry and failure checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SECTIONS, NOW, PAGE, SAMPLE, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, page=PAGE, expected=0, final=cli.URL):
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    with patch.object(cli, "datetime", Clock), patch.object(cli, "SECTIONS", SECTIONS), patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    data = invoke("--match", "putney")
    assert data["meta"]["paging_complete"] and data["meta"]["listed"] == 3
    assert data["meta"]["latest_data"] == SAMPLE["modified"] and len(data["results"]) == 1
    assert data["results"][0]["name"] == "Mortlake ferry"
    assert invoke("--match", "CLARENCE")["results"][0]["trip_minutes"] == 3
    assert len(invoke()["results"]) == 3
    for term in ("", "unknown"):
        invoke("--match", term, expected=2)
    assert "year old" in invoke(page=PAGE.replace("2026", "2024"))["meta"]["limitation"]
    invoke("--match", "missing", final=cli.URL + "?home", expected=6)
    overview = '<div class="nsw-wysiwyg-content nsw-accordion__overview"><p>Free service.</p></div>'
    update = ('<h2>Community update</h2><ul><li><a href="/sites/default/files/work.pdf">Works</a></li>'
              '<li><a href="https://example.invalid/ignore">Other</a></li></ul>')
    page = PAGE.replace("</h2>", "</h2>" + overview).replace("</div></div>", update + "</div></div>", 1)
    data = invoke(page=page)
    assert data["meta"]["overview"] == "Free service."
    assert invoke(page=page.replace("Free service.", "<del>Free service.</del>"))["meta"]["overview"] is None
    assert data["results"][0]["community_updates"] == [
        dict(title="Works", url="https://" + cli.HOST + "/sites/default/files/work.pdf")]
    names = invoke("--match", "Wymah ferry", page=PAGE.replace("Putney punt", "Wymah ferry"))["results"]
    assert [r["name"] for r in names] == ["Wymah ferry", "Mortlake ferry"]
    # A different crossing's directions cannot stand in for the named ferry.
    damaged = PAGE.replace("Putney punt", "Wymah ferry").replace("6 minutes.", "Unknown")
    invoke("--match", "Wȳmah ferry", page=damaged, expected=6)
    invoke(page=PAGE.replace("</html>", "<a rel='next'>Next</a></html>"), expected=6)
    for withdrawn in ("<del>24 hours</del>", '<span style="display: none">24 hours</span>'):
        invalid = invoke(page=PAGE.replace("24 hours", withdrawn))
        assert invalid["meta"]["skipped"][0]["row"] == "Lawrence ferry"
    for old, name in (("<p>Vehicles with long overhang will have problems boarding the ferry at low tide.</p>", "Lawrence"),
                      ("6 minutes.", "Wymah"), ("<p><strong>Putney side</strong></p>", "Mortlake")):
        page = PAGE.replace(old, "")
        data = invoke(page=page)
        assert len(data["results"]) == 2 and data["meta"]["listed"] == 3
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["skipped"][0]["row"] == name + " ferry"
        invoke("--match", name, page=page, expected=6)
    for old, new in (("2026", "2028"), ("Trip duration", "Distance"),
                     (SAMPLE["cards"]["Wymah"], ""), (SAMPLE["cards"]["Wymah"], SAMPLE["cards"]["Lawrence"]),
                     ("</html>", ""), ("</html>", '<a rel="next"></a></html>')):
        invoke(page=PAGE.replace(old, new), expected=6)
    invoke(page="", expected=6)
    invoke(page=cli.nzfetch.Blocked("403"), expected=4)
    invoke(page=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(page=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    raise SystemExit(main())
