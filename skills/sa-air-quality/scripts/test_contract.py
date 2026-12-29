#!/usr/bin/env python3
"""Offline EPA RSS checks."""
from contextlib import redirect_stdout
from datetime import timedelta
import io
import json
import xml.etree.ElementTree as ET
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import NOW, PAGE, SKILL, fixture


def invoke(*args, page=PAGE, failure=None, code=0, now=NOW):
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(
            cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = now
        assert cli.main([*args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    data = invoke()
    assert data["meta"]["retrieved_at"].startswith("2026-12-23T11:10")
    assert data["meta"]["total_stations"] == 10
    # In the next report CO 1 Hour moved from the end to between NO2 and O3.
    rss = ET.fromstring(PAGE)
    description = rss.find("./channel/item/description")
    table = ET.fromstring(description.text)
    for row in table.findall(".//tr"):
        co = row[-1]
        row.remove(co)
        row.insert(7, co)
    description.text = ET.tostring(table, encoding="unicode")
    reordered = ET.tostring(rss, encoding="unicode")
    assert invoke(page=reordered)["results"] == data["results"]
    invoke(page=reordered.replace("CO 1 Hour", "CO 8 Hours"), code=6)
    for row in table.findall(".//tr"):
        row.append(ET.fromstring(ET.tostring(row[-1])))
    description.text = ET.tostring(table, encoding="unicode")
    invoke(page=ET.tostring(rss, encoding="unicode"), code=6)
    unavailable = invoke(page=PAGE.replace("17.5", "N/A"))
    assert unavailable["results"][0]["pm10_1h_ug_m3"] is None
    assert unavailable["results"][0]["pm10_24h_ug_m3"] == 18.5
    assert unavailable["meta"]["partial"] and "CBD: PM10 1 Hour" in unavailable["meta"]["unavailable"]
    damaged = PAGE.replace("17.5", "broken", 1)
    assert invoke("--place", "whyalla", page=damaged) == invoke("--place", "whyalla")
    partial = invoke(page=damaged)
    assert partial["meta"]["partial"] and partial["meta"]["unavailable"] == ["CBD: PM10 1 Hour"]
    assert partial["results"][0]["pm10_1h_ug_m3"] is None
    assert partial["results"][0]["pm10_24h_ug_m3"] == 18.5
    assert partial["results"][1:] == data["results"][1:]
    for value in ("&lt;del&gt;17.5&lt;/del&gt;", "&lt;span&gt;N/A&lt;/span&gt;"):
        damaged = PAGE.replace("17.5", value, 1)
        assert invoke("--place", "whyalla", page=damaged) == invoke("--place", "whyalla")
        assert invoke(page=damaged) == partial
    hidden = PAGE.replace("&lt;td&gt;17.5", '&lt;td hidden="hidden"&gt;17.5', 1)
    assert invoke(page=hidden) == partial
    invoke(page=PAGE.replace("CBD", "&lt;span&gt;CBD&lt;/span&gt;"), code=6)
    invoke(page=PAGE.replace("&lt;td&gt;17.5", '&lt;td colspan="2"&gt;17.5', 1), code=6)
    assert invoke("--place", "whyALLA")["meta"]["returned"] == 2
    assert invoke("--place", "Oliver")["results"][0]["so2_1h_ppm"] == 0
    invoke("--place", "zzz", code=2)
    invoke("--place", " ", code=2)
    assert "three hours" in invoke(now=NOW + timedelta(hours=3))["meta"]["note"]
    invoke(now=NOW - timedelta(hours=1), code=6)
    winter = PAGE.replace("23/12", "23/06").replace("2026-12-23", "2026-06-23")
    assert invoke(page=winter, now=NOW.replace(month=6, hour=22))["meta"]["latest_data"].endswith("+09:30")
    for day in ("05/04", "04/10"):
        changed = PAGE.replace("23/12", day).replace("9:00 pm", "2:00 am")
        try:
            cli.parse(changed, NOW)
        except ValueError as exc:
            assert "daylight" in str(exc)
        else:
            raise AssertionError("DST transition accepted")
    duplicate = PAGE.replace("</channel>", PAGE[PAGE.index("<item>"):PAGE.index("</channel>")] + "</channel>")
    for bad in ("", "<rss/>", PAGE[:-8], duplicate, PAGE.replace("PM10", "PM1"),
                PAGE.replace("Walls St", "Schulz Reserve"), PAGE.replace("CBD", "Old site"),
                PAGE.replace("+21%", "+20%"), PAGE.replace("23/12", "31/13"),
                PAGE[:PAGE.rindex("&lt;tr&gt;")] + PAGE[PAGE.index("&lt;/tbody&gt;"):]):
        invoke(page=bad, code=6)
    invoke(failure=cli.nzfetch.Blocked("403"), code=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(SKILL))
