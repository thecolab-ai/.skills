#!/usr/bin/env python3
"""Check repository contracts and run the offline UC timeline fixtures."""
import json
from pathlib import Path

from smoke_test import fixtures
from contract_test import audit_skill



# Search ignores source typography, including embedded entities.
import cli
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty_listing():
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch
    from smoke_test import section
    values = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    prefix = f'<html><link rel="canonical" href="{cli.URL}"><script>"dateModified": "2026-12-10"</script>'
    empty = prefix + section(2026, values[:0]) + "</html>"

    def invoke(source, options, final=cli.URL):
        output = io.StringIO()
        reply = (source.encode(), "text/html", final)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(output):
            code = cli.main([] + options)
        return code, output.getvalue()

    assert invoke(empty, ["--json"])[0] == 6
    assert invoke(empty.replace("</h5>", "</h5>Timeline unavailable"), ["--json"])[0] == 6
    mixed = empty.replace("</html>", section(2027, values[2:]) + "</html>")
    assert invoke(mixed, ["--year", "2026", "--json"])[0] == 6
    for options in ([], ["--year", "2027"]):
        code, raw = invoke(mixed, options + ["--json"])
        assert code == 0, raw
        data = json.loads(raw)
        assert [r["year"] for r in data["results"]] == [2027, 2027]
        assert data["meta"]["partial"] and data["meta"]["source_count"] == 2
        assert "2026" in " ".join(data["meta"]["warnings"])
    assert invoke(mixed, ["--search", "unknown", "--json"])[0] == 6
    complete = prefix + section(2026, values[:2]) + section(2027, values[2:]) + "</html>"
    complete = complete.replace("14 - 26", "14 — 26").replace("Sample examination", "Semester One examination")
    for day in ("2026-12-24", "2027-01-01", "2027-01-04"):
        code, raw = invoke(complete, ["--on", day, "--json"])
        assert code == 0 and json.loads(raw)["results"][0]["year"] == 2026
    for day in ("2027-01-05", "2027-02-29", "20270101"):
        assert invoke(complete, ["--on", day, "--json"])[0] == 2
    for term in ("exams", "Semester–1", "examination"):
        code, raw = invoke(complete, ["--on", "2027-06-26", "--search", term, "--json"])
        doc = json.loads(raw)
        assert code == 0 and len(doc["results"]) == 1 and doc["meta"]["warnings"]
        assert "No sessions on Friday" in doc["results"][0]["event"]
    code, raw = invoke(complete, ["--search", "exams", "--json"])
    assert code == 0 and json.loads(raw)["meta"]["returned"] == 1  # Exclude "Example closure".
    duplicate_body = complete.replace("<h3>", '<div class="cmp-timeline__text"></div><h3>', 1)
    code, raw = invoke(duplicate_body, ["--json"])
    assert code == 0 and json.loads(raw)["meta"]["skipped_count"] == 1
    quoted = complete.replace('class="cmp-timeline__text"', "class='cmp-timeline__text'", 1)
    code, raw = invoke(quoted, ["--json"])
    assert code == 0 and json.loads(raw)["meta"]["returned"] == 4
    orphan = quoted.replace("</html>", "<div class='cmp-timeline__text'>More dates</div></html>")
    assert invoke(orphan, ["--json"])[0] == 6
    assert invoke(complete, ["--json"], cli.URL + "/other")[0] == 6
    renamed = section(2026, values).replace(cli.ITEM, "other").replace("cmp-timeline__text", "body")
    assert invoke(prefix + renamed + "</html>", ["--json"])[0] == 6


if __name__ == "__main__":
    check_empty_listing()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixtures()
        result["checks"].append("UC timeline and failure fixtures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
