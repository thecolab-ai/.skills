#!/usr/bin/env python3
"""Check mine identities and spatial filters offline."""
from datetime import datetime
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
F = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text())


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=tz)


def archive(edit=None, year=2026, schema=None):
    marks = []
    for pos, (values, xy) in enumerate(F["sites"], 1):
        attrs = "".join(f'<SimpleData name="{k}">{v}</SimpleData>' for k, v in zip(F["fields"], values))
        marks.append(F["placemark"].format(pos=pos, name=values[1], attrs=attrs, coords=xy))
    xml = '<kml><Document><name>MINESITES</name>' + "".join(marks) + "</Document></kml>"
    if edit:
        xml = xml.replace(*edit)
    fields = "".join(f'<SimpleField name="{k}"/>' for k in (schema or F["fields"]))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(zipfile.ZipInfo("MINESITES.kml", (year, 12, 20, 0, 0, 0)), xml)
        z.writestr("MINESITES_kml.kml", "<Schema>" + fields + "</Schema>")
    return buf.getvalue()


def check(*args, raw=None, code=0, **changes):
    reply = raw if raw is not None else archive(**changes)
    if isinstance(reply, bytes):
        reply = (reply, "application/zip", cli.URL)
    with patch.object(cli, "datetime", Clock), patch.object(cli, "PAGE", 2), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        data = cli.lookup(args)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    return data


def checks():
    first = check()
    assert first["meta"]["next_page"] == 2 and first["meta"]["total"] == 3
    assert first["meta"]["latest_data"] == "2026-12-20"
    last = check("--page", "2")
    assert last["meta"]["paging_complete"] and last["results"][0]["mining_method"] == "Surface"
    both = check("--commodity", "lithium", "--name", "SAMPLE", "--bbox", "130.7,-13,131,-12")
    assert both["results"] == first["results"] and both["results"][1]["mining_method"] is None
    geo = check("--status", "operating MINE", "--format", "geojson")
    assert len(geo["features"]) == 1 and geo["features"][0]["geometry"]["coordinates"] == [136.8, -12.3]
    for args in (("--page", "3"), ("--name", "nope"), ("--status", "active"), ("--commodity", " "),
                 ("--commodity", "Copper"), ("--bbox", "144,-20,145,-15"), ("--bbox", "nan,-1,1,1")):
        check(*args, code=2)
    for edit, count in [(("136.8", "nan"), 1), (("123", "124"), 2), (("Bauxite", ""), 1)]:
        data = check(edit=edit)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == count
        assert data["meta"]["total"] + count == 3
    with patch.dict(F, sites=[*F["sites"][:2], [F["sites"][0][0], "nan,-12.3,0"]]):
        data = check()
        assert data["meta"]["skipped_count"] == 2
        assert [r["modat_id"] for r in data["results"]] == ["124"]
    check(edit=("<kml>", '<?xml version="1.0" encoding="unknown-xyz"?><kml>'), code=6)
    check(schema=F["fields"][:-1], code=6)
    check(edit=("kml_2", "kml_4"), code=6)
    assert "90 days old" in check(year=2025)["meta"]["notice"]
    check(year=2027, code=6)
    check(raw=archive()[:-40], code=6)
    check(raw=(archive(), "application/zip", cli.URL + "#layer"))
    check(raw=(archive(), "application/zip", cli.URL.replace("MINESITES", "OTHER")), code=6)
    check(raw=cli.nzfetch.RateLimited("429"), code=4)
    check(raw=cli.nzfetch.Blocked("403"), code=4)
    check(raw=cli.nzfetch.FetchError("timeout"), code=5)


def project_labels():
    extra = '<SimpleData name="MIN_FIELD">Sample field</SimpleData>' \
            '<SimpleData name="OCCUR_SIZE">Medium</SimpleData><SimpleData name="MODEL">pegmatite</SimpleData>'
    with patch.dict(F, placemark=F["placemark"].replace("{attrs}", "{attrs}" + extra)):
        data = check("--name", "‘Mt.—Tōdd’", edit=("East", "Mount Todd"))
    row, = data["results"]
    assert row["name"] == "Mount Todd"
    assert (row["mineral_field"], row["occurrence_size"], row["deposit_model"]) == (
        "Sample field", "Medium", "pegmatite")
    with patch.object(cli, "lookup", return_value=data), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--name", "Mt Todd"]) == 0
    assert all(value in out.getvalue() for value in ("Sample field", "Medium", "pegmatite"))
    site, = check("--name", "sample grants", edit=("Sample UG", "Sample (Grants UG)"))["results"]
    assert site["modat_id"] == "124" and site["deposit_model"] is None
    check("--name", "Sample (Grants)", edit=("Sample UG", "Sample (Grants UG)"), code=2)
    with patch.dict(F, sites=[
        [[*values[:1], name, *values[2:]], xy]
        for (values, xy), name in zip(F["sites"], ("Finniss (Grants)", "Finniss (Grants UG)", "East"))
    ]):
        for name in ("Finniss (Grants)", "Finniss （Grants）", "Finniss &#40;Grants&#41;"):
            assert [r["modat_id"] for r in check("--name", name)["results"]] == ["123"]
        for name in ("(", ")", "Finniss Grants"):
            assert check("--name", name)["meta"]["total"] == 2
    for label in ("Rare earth elements", "rare-earths"):
        point, = check("--commodity", label, edit=("Bauxite", "REE"))["results"]
        assert point["major_commodity"] == "REE"
    check("--name", "()", code=2)


# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    with patch.dict(F, sites=[]):
        raw = archive()
        changed = archive(edit=("</Document>", "<feature/></Document>"))
    check(raw=raw, code=6)
    check("--page", "2", raw=raw, code=6)
    check(raw=changed, code=6)
    check("--name", "missing", edit=("136.8", "nan"), code=6)


def smoke_labels():
    import smoke_test
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(archive(), "application/zip", cli.URL)), \
            redirect_stdout(io.StringIO()) as out:
        assert smoke_test.main() == 0
    assert "[PASS] fixture" in out.getvalue() and "[PASS] live" in out.getvalue()


if __name__ == "__main__":
    project_labels()
    check_empty()
    checks()
    smoke_labels()
    raise SystemExit(run_contract_test(SKILL))
