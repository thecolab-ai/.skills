#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402



# Search ignores source typography, including embedded entities.
import cli
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    import re
    from unittest.mock import patch
    from smoke_test import CONFERENCE, INDEX, SAMPLE, invoke
    from contextlib import redirect_stdout
    import io

    bad = (b'<a href="/our-motels/other" data-category="Navigation" data-action="Header Link" '
           b'data-name="Nelson">Nelson</a>')
    directory = INDEX.replace(b"1 motels", b"2 motels").replace(b"</html>", bad + b"</html>")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(directory, "", cli.INDEX)):
        code, data = invoke("list")
        m = data["meta"]
        assert not code and m["partial"] and m["returned"] == m["skipped_count"] == 1
        assert m["total"] == 2 and "Nelson" in m["skipped"][0]
        assert invoke("get", "Nelson")[0] == 6
    features = (b'<div class="features__list motel_features__list_readmore readmore__details">'
                b'<span><ul><li>Ski storage &amp; drying</li><li>Parking&nbsp;</li></ul></span></div>')
    assert cli.features(SAMPLE.decode()) is None
    assert cli.features(features.decode().replace("</li>", "", 1)) is None
    # Additional panel attributes must not hide a valid room.
    changed = SAMPLE.replace(b'<div class="motal-room__list', b'<div role="group" class="motal-room__list')
    assert cli.rooms(changed.decode(), "Wānaka") == cli.rooms(SAMPLE.decode(), "Wānaka")
    wrapped = SAMPLE.replace(b' id="heading0"', b'\nid="heading0"')
    assert cli.rooms(wrapped.decode(), "Wānaka") == cli.rooms(SAMPLE.decode(), "Wānaka")
    misplaced = SAMPLE.replace(b' id="heading0"', b'').replace(b'<a href=', b'<a id="heading0" href=')
    orphan = CONFERENCE.replace(b'motal-room__list', b'other-list')
    uncounted = SAMPLE.replace(b'<div class="motal-room__list', orphan + b'<div class="motal-room__list')
    for broken in (misplaced, uncounted):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                (INDEX, "", cli.INDEX), (broken, "", cli.INDEX + "/wanaka")]):
            assert invoke("get", "Wanaka")[0] == 6
    for marker in (b'heading1', b'href="#room_1"', b'motal-room__details'):
        page = features + SAMPLE.replace(b"</section>", CONFERENCE.replace(marker, b"") + b"</section>")
        replies = [(directory, "", cli.INDEX), (page, "", cli.INDEX + "/wanaka")]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies * 2):
            code, data = invoke("get", "Wānaka")
            m = data["meta"]
            assert not code and m["features"] == ["Ski storage & drying", "Parking"]
            assert m["partial"] and m["skipped"] == ["Conference Room"] and m["skipped_count"] == 1
            assert m["directory_skipped_count"] == 1 and "Nelson" in m["directory_skipped"][0]
            assert m["returned"] == 1 and m["total"] == 2
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main(["get", "Wanaka"]) == 0
                assert "Ski storage & drying" in out.getvalue() and "Skipped 1 destination" in out.getvalue()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(INDEX + b'<link rel = "next">', {}, cli.INDEX)):
        assert invoke("list")[0] == 6
    index = re.sub(b"<a .*?</a>", b"", INDEX).replace(b"1 motels", b"0 motels")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(index, {}, cli.INDEX)):
        code, empty = invoke("list")
        assert code == 6 and empty["error"]["code"] == 6
    rooms = re.sub(b'id="motel_rooms">.*?</section>', b'id="motel_rooms"></section>', SAMPLE, flags=re.S)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[(INDEX, {}, cli.INDEX), (rooms, {}, cli.INDEX + "/wanaka")]):
        code, empty = invoke("get", "Wanaka")
        assert code == 6 and empty["error"]["code"] == 6
        assert empty["meta"]["hours"]["Weekends"] == "9:00AM - 4:00PM"
        assert empty["meta"]["address"] == "2 Dunmore Street, Wānaka"
    for target, expected in ((cli.INDEX + "/wanaka/", 0), (cli.INDEX, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[(INDEX, "", cli.INDEX), (SAMPLE, "", target)]):
            assert invoke("get", "Wanaka")[0] == expected
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
