#!/usr/bin/env python3
"""Exercise DBF, point geometry and catalogue checks offline."""
from datetime import datetime
import io
import json
from pathlib import Path
import struct
from unittest.mock import patch
import zipfile

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
F = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text())


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 24, tzinfo=tz)


def archive(layer, year=2026, change=None, crs=4283, truncate=False, mismatch=False, empty=False):
    base = cli.LAYERS[layer][2]
    fields = F["columns"].copy()
    rows = [] if empty else [r[:] for r in F["values"]]
    if layer == "discharges":
        fields = {("DISTYPE" if k == "ACTIVITY" else k): v for k, v in fields.items()}
        fields.update(LICTYPE=50, DISPTID=30)
        for i, row in enumerate(rows):
            row[2:4] = ["Sewage", "WDLTBA"]
            row.extend(["Waste Discharge Licence", f"Outlet {i}"])
    fields["LAISKEY"] = 20
    for row, parcel in zip(rows, ["045     01860", "", "x"]):
        row.append(parcel)
    if change:
        i, j, value = change
        rows[i][j] = value
    dbf = bytearray(32)
    struct.pack_into("<BBBBIHH", dbf, 0, 3, year-1900, 12, 22, len(rows), 33+32*len(fields), 1+sum(fields.values()))
    for name, length in fields.items():
        dbf.extend(struct.pack("<11sc4xB15x", name.encode(), b"C", length))
    dbf.append(13)
    shp = bytearray(100)
    struct.pack_into(">I20xI", shp, 0, 9994, 50+14*len(rows))
    struct.pack_into("<II", shp, 28, 1000, 1)
    for i, row in enumerate(rows):
        dbf.extend(b" " + b"".join((v if isinstance(v, bytes) else v.encode()).ljust(w) for v, w in zip(row, fields.values())))
        shp.extend(struct.pack(">II", i+1, 10))
        lon = 133.0 if mismatch and not i else float(row[7])
        shp.extend(struct.pack("<Idd", 1, lon, float(row[6])))
    dbf.append(26)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(base+".dbf", dbf[:-8] if truncate else dbf)
        z.writestr(base+".shp", shp)
        z.writestr(base+".prj", f'GEOGCS[AUTHORITY["EPSG",{crs}]]')
        z.writestr(base+".cpg", "UTF-8")
    return buf.getvalue()


def check(*args, layer="sites", code=0, raw=None, suffix="", extra="", **kw):
    url, filename, _, _ = cli.LAYERS[layer]
    link = "https://ftp-dlrm.nt.gov.au/main.html?download&weblink=" + "a"*32 + "&realfilename=" + filename
    page = f'<a rel="dc:rights">Creative Commons Attribution</a><a href="{link}">ZIP</a>{extra}</html>'
    reply = raw if raw is not None else archive(layer, **kw)
    if isinstance(reply, bytes):
        reply = (reply, "application/zip", link)
    portal = (page.encode(), "text/html", url + suffix)
    with patch.object(cli, "datetime", Clock), patch.object(cli, "PAGE", 2), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[portal, reply]):
        data = cli.lookup([layer, *args])
    assert data.get("error", {}).get("code", 0) == code, data.get("error")
    assert data["meta"]["source_url"] == url and data["meta"]["retrieved_at"].endswith("Z")
    return data


def checks():
    path = "https://ftp-dlrm.nt.gov.au/main.html"
    params = "realfilename=" + cli.LAYERS["sites"][1] + "&download&weblink=" + "a"*32
    check(raw=(archive("sites"), "application/zip", path + "?" + params))
    check(raw=(archive("sites"), "application/zip", path), code=6)
    check(extra="<a rel = 'next'>Next</a>", code=6)
    check(suffix="/")
    check(suffix="/other", code=6)
    for layer in cli.LAYERS:
        check(layer=layer, empty=True, code=6)
    check("--page", "2", empty=True, code=6)
    check("--licence", "absent", change=(0, 4, ""), code=6)
    check("--bbox", "140,-15,142,-12", code=6)
    first = check()
    m = first["meta"]
    assert m["next_page"] == 2 and m["total"] == 3 and m["latest_data"] == "2026-12-22"
    assert m["partial"] and m["unmapped_count"] == 1 and m["unmapped"][0]["licence"] == "426"
    last = check("--page", "2", "--format", "geojson")
    assert last["features"][0]["geometry"] is None and last["meta"]["paging_complete"]
    assert check("--licence", "epl305", "--licensee", "EXAMPLE")["results"] == first["results"]
    assert check("--licence", "‘ĒPL–305’")["results"] == first["results"]
    assert check("--licence", "EPL 305")["results"] == first["results"]
    for bad in ("-426", "EPL305-", "EPL--305", "EPL3’05"):
        check("--licence", bad, code=2)
    for parcel in (b"bad\xff", b"bad\x00"):
        result = check("--licence", "EPL305", change=(0, -1, parcel))
        assert result["meta"]["total"] == 2 and result["meta"]["skipped_count"] == 0
        assert result["results"][0]["laiskey"] is None
        assert result["meta"]["partial"] and result["meta"]["unreadable_laiskey"] == ["51"]
    check("--licence", "EPL30-5", code=2)
    check("--licence", " ’ ", change=(0, 4, ""), code=2)
    assert check("--licence", "WDL—171", layer="discharges", change=(0, 3, "WDL171"))["meta"]["total"] == 1
    assert first["results"][0]["laiskey"] == "045     01860"
    assert first["results"][1]["laiskey"] is None
    assert last["features"][0]["properties"]["laiskey"] == "x"
    assert check("--licence", "426")["results"][0]["longitude"] is None
    geo = check("--bbox", "130.88,-13,130.9,-12", "--format", "geojson")
    assert len(geo["features"]) == 1 and geo["features"][0]["geometry"]["coordinates"] == [130.889171, -12.426082]
    d = check("--status", "historical", "--activity", "Sewage", layer="discharges")["results"]
    assert len(d) == 1 and d[0]["discharge_point"] == "Outlet 1" and d[0]["document_url"] is None
    for label in ("Abattoir", "Abbatoir"):
        row, = check("--activity", label, layer="discharges", change=(0, 2, "Abbatoir"))["results"]
        assert row["activity"] == "Abbatoir" and row["laiskey"] == "045     01860"
    check("--activity", "Abattoir", change=(0, 2, "Abbatoir"), code=2)
    for args in (("--page", "3"), ("--status", "expired"), ("--activity", " "), ("--licensee", " ’ "), ("--licence", "EPL"),
                 ("--bbox", "nan,-1,1,1"), ("--licensee", "absent")):
        check(*args, code=2)
    assert check(change=(0, 0, "52"))["meta"]["skipped_count"] == 2
    assert check(change=(0, 4, ""))["meta"]["skipped_count"] == 1
    assert check(change=(0, 5, "https://example.org"))["results"][0]["document_url"] is None
    assert check(mismatch=True)["meta"]["unmapped_count"] == 2
    assert "31 days" in check(year=2025)["meta"]["notice"]
    for kw in [dict(year=2027), dict(crs=4326), dict(truncate=True), dict(raw=b"bad")]:
        check(code=6, **kw)
    check(raw=cli.nzfetch.RateLimited("429"), code=4)
    check(raw=cli.nzfetch.Blocked("403"), code=4)
    check(raw=cli.nzfetch.FetchError("timeout"), code=5)


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(SKILL))
