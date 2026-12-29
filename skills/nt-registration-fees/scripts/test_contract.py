#!/usr/bin/env python3
"""Audit the skill and exercise NT registration fee summaries without network access."""
import json
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures, fixture  # noqa: E402
import cli


def invoke(page, group="light", final=cli.SOURCE, code=0, human=False):
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final)), \
            redirect_stdout(StringIO()) as out:
        assert cli.main([group] if human else [group, "--json"]) == code, out.getvalue()
    return out.getvalue() if human else json.loads(out.getvalue())


def check_schedule():
    page = fixture()
    invoke(page, final=cli.SOURCE + "/outage", code=6)
    invoke(page + "<a rel='next'>", code=6)
    invoke(page + '<a rel = "next">2</a>', code=6)
    invoke(page.replace("6 months", "<del>6 months</del>"), code=6)
    for label in ('<tr style="text-decoration:line-through"><td>0001', '<tr><td>0&#xfffd;'):
        assert invoke(page.replace("<tr><td>0001", label))["meta"]["skipped_count"] == 1
    assert "400 days" in invoke(page.replace("2026", "2020"))["meta"]["warning"]
    assert invoke(page.replace("Trader's", "Trader’s"), "“Līght”")["meta"]["returned"] == 15
    for replacement in ("", "TBC", "�", "<s>$305.00</s>"):
        broken = page.replace("0001 - 0500</td><td>$1,040.25", "0001 - 0500</td><td>" + replacement)
        doc = invoke(broken)
        m = doc["meta"]
        assert m["total"] == 15 and m["returned"] == len(doc["results"]) == 14
        assert m["partial"] and m["skipped_count"] == 1
        assert m["skipped"][0]["item"] == "0001 - 0500" and "less than" in m["skipped"][0]["group"]
        assert doc["results"][0]["item"] == "0501 - 1000"
    assert "row 1 0001 - 0500" in invoke(broken, human=True)
    missing = invoke(page.replace("<td>0001 - 0500</td>", ""))
    assert missing["meta"]["skipped"][0]["item"] is None
    duplicate = invoke(page.replace("0501 - 1000", "0001 – 0500"))
    assert duplicate["meta"]["skipped"][0]["row"] == 2
    conflict = page.replace("0501 - 1000</td><td>$1,040.25", "0001 - 0500</td><td>$900.25")
    doc = invoke(conflict)
    assert [s["row"] for s in doc["meta"]["skipped"]] == [1, 2]
    assert all(r["item"] != "0001 - 0500" for r in doc["results"])
    ev = invoke(page.replace('colspan="4"', 'colspan="2"'), "electric")
    assert len(ev["results"]) == 2 and ev["meta"]["skipped"][0]["item"] == "Sample hybrid vehicle"
    wrong = page.replace('<td>Sample hybrid vehicle</td><td colspan="4">',
                         '<td colspan="4">Sample hybrid vehicle</td><td>')
    assert invoke(wrong, "electric")["meta"]["skipped_count"] == 1
    pdf = "https://nt.gov.au/_media/docs/fees.pdf"
    extra = (f'<a href="{pdf}">breakdown of light vehicle registration fees <span>PDF</span></a>'
             '<p>Discount for eligible plug-in electric vehicles from July.</p>'
             '<p>Inspectors must not charge more.</p>')
    assert invoke(page + extra)["meta"]["breakdown_url"] == pdf
    assert pdf in invoke(page + extra, human=True)
    assert "breakdown_url" not in invoke(page + extra, "trailer")["meta"]
    assert "breakdown_url" not in invoke(page + extra.replace("_media", "other"))["meta"]
    assert "from July" in invoke(page + extra, "electric")["meta"]["condition"]
    assert "must not charge more" in invoke(page + extra, "inspection", human=True)
    invoke(page + "<p><del>They must not charge more.</del></p>", "inspection", code=6)
    other = page.replace("Row 0</td><td>$1,040.25", "Vehicles over 4.5 tonnes</td><td>$36 (plus one week’s vehicle registration)")
    assert not invoke(other, "other")["meta"]["partial"]


def main():
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        exercise_fixtures()
        result["checks"].append("fee_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    check_schedule()
    raise SystemExit(main())
