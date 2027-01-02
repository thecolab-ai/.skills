#!/usr/bin/env python3
"""Offline checks: the real closing report, odd records, failures and the repository contract."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
from contract_test import audit_skill  # noqa: E402

XML = (ROOT / "tests/fixtures/report.xml").read_text(encoding="utf-8")
TODAY = cli.nztime.now().date().isoformat()


def call(*args, code=0, page=XML, as_json=True):
    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(out), redirect_stderr(err):
        got = cli.main([*args, *(["--json"] if as_json else [])])
    assert got == code, (got, out.getvalue(), err.getvalue())
    if not as_json:
        return out.getvalue() + err.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and "status" not in data
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def edit(*pairs):
    page = XML
    for old, new in pairs:
        assert old in page, old
        page = page.replace(old, new)
    return page


def check_fixtures():
    data = call()
    (row,), meta = data["results"], data["meta"]
    assert row["field_label"] == "Closed For Season" and row["reported_local"] == meta["latest_data"] == "2026-10-20T08:25"
    assert [(t["name"], t["label"]) for t in row["tows"]] == [
        ("Whangaehu Tow", "Closed"), ("Aorangi Tow", "Closed"), ("Banana Gully Portable Tow", "Closed")]
    assert [(t["name"], t["group"]) for t in row["other_facilities"]] == [
        ("Cat Skiing", "Park / Pipe"), ("Ticket Office - Shop", "Cafes")]
    # "Open (4WD)" never travels without the locked gate.
    assert row["road"]["label"] == "Open (4WD)" and "will be locked" in row["road"]["detail"]
    assert "@" not in json.dumps(data) and "000 0000" not in json.dumps(data) and row["left_out"] == {"contact details": 1}
    assert "you will need a key" in row["road"]["detail"] and "Farm Gate" in row["road"]["detail"]
    # The number goes, the sentence that held it stays.
    assert f"or phone {cli.REMOVED} (and leave a message)" in row["road"]["detail"]
    assert row["snow"]["base_cm"] == 0 and row["snow"]["latest_fall_cm"] == 1 and row["snow"]["detail"] is None
    assert row["weather"]["temperature_c"] == 11 and row["opening_date"] is None
    assert "days old" in meta["warnings"][0] and not meta["partial"]
    text = call(as_json=False)
    assert "will be locked" in text and "Aorangi Tow: Closed" in text and cli.PAGE in text

    # A fresh report carries no age warning.
    fresh = edit(("2026-10-20", TODAY), ("Closed For Season", "Open"))
    data = call(page=fresh)
    assert data["results"][0]["age_days"] == 0 and not any("days old" in w for w in data["meta"]["warnings"])

    # Odd values are named, the rest is returned, and nothing turns into zero.
    odd = edit(("<base>0</base>", "<base>10-20</base>"), ("<upperbase>0</upperbase>", "<upperbase></upperbase>"),
               ("<name>Aorangi Tow</name>", "<name></name>"))
    data = call(page=odd)
    row = data["results"][0]
    assert data["meta"]["partial"] and row["snow"]["base_cm"] is None and row["snow"]["upper_base_cm"] is None
    assert len(row["tows"]) == 2 and row["skipped"] == ["facility: no name", "snow base (published as '10-20')"]
    data = call(page=edit(("<road>", "<track>"), ("</road>", "</track>")))
    assert data["results"][0]["road"]["label"] is None and data["meta"]["partial"]
    data = call(page=edit(("<name>Lifts</name>", "<name>Tows</name>")))
    assert data["results"][0]["tows"] is None and "rope tows" in data["results"][0]["skipped"]
    advice = call(page=edit(("<information>", "<information>Avalanche risk is high. ")))["results"][0]
    assert advice["left_out"]["avalanche advice"] == 1 and "CLOSED" in advice["information"]

    shut = edit(("<detail>As the Tukino", "<detail>Shut by avalanche & slips. As the Tukino"))
    assert call(page=shut)["results"][0]["road"]["detail"].startswith("Shut by avalanche & slips.")

    # A closure is not lost because its sentence also holds a phone number, or a date that looks like one.
    shut = edit(("<detail>As the Tukino", "<detail>Road CLOSED by washout, ring 027 000 0000. Opens 05-06-2027. As the Tukino"))
    assert call(page=shut)["results"][0]["road"]["detail"].startswith(
        f"Road CLOSED by washout, ring {cli.REMOVED}. Opens 05-06-2027. As the")
    # Web entities typed into the text do not lose the report.
    typed = call(page=edit(("<brief>Sunny</brief>", "<brief>Sunny&nbsp;&ndash; mild</brief>")))["results"][0]
    assert typed["weather"]["summary"] == "Sunny \u2013 mild"
    # No time printed: the date still dates the report.
    for clock, want in (("<time></time>", "2026-10-20"), ("<time>8:25:10</time>", "2026-10-20T08:25")):
        data = call(page=edit(("<time>08:25</time>", clock)))
        assert data["results"][0]["reported_local"] == want and data["meta"]["partial"] == ("T" not in want)

    call("--field", "turoa", code=2)
    call(code=4, page=cli.nzfetch.Blocked("challenge"))
    assert call(code=4, page=cli.nzfetch.RateLimited("429", retry_after="9"))["error"]["retry_after"] == "9"
    call(code=5, page=cli.nzfetch.FetchError("timed out"))
    for page in ("", "<html></html>", XML[:900], edit(("SingleField", "MultiField")), edit(("<name>Tukino</name>", "<name>Turoa</name>")),
                 edit(("2026-10-20", "2099-10-20")), edit(("2026-10-20", "")), edit(("Closed For Season", "")),
                 XML.replace("<report", "<!DOCTYPE report><report")):
        call(code=6, page=page)


if __name__ == "__main__":
    report = audit_skill(ROOT)
    if report["ok"]:
        check_fixtures()
        report["checks"].append("snow report fixtures")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    raise SystemExit(0 if report["ok"] else 1)
