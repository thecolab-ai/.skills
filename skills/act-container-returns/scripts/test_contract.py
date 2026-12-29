#!/usr/bin/env python3
"""Offline verification of paired markers, addresses, closure notices and schedules."""
import json
import io
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import INDEX, DETAIL, SAMPLE, fixtures
from contract_test import audit_skill


def checks():
    fixtures()
    point = ["--point", "mitchell"]
    with patch.object(cli, "fetch") as fetch:
        for bad in (["--search", " "], ["--point", "../bad"], ["--unknown"], point + ["--search", "ACT"]):
            assert cli.lookup(bad)["error"]["code"] == 2
        fetch.assert_not_called()
        fetch.return_value = INDEX
        assert cli.lookup(["--search", "Cásh–back   depot"])["results"][0]["slug"] == "mitchell"
        assert cli.lookup(["--search", "missing"])["error"]["code"] == 2
        assert cli.lookup(["--point", "unknown"])["error"]["code"] == 2
        mapped = INDEX.replace('class="marker"', 'class="marker" data-lat="-35.2" data-lng="149.1"')
        assert cli.lookup(["--search", "cashback"])["results"][0]["slug"] == "mitchell"
        fetch.return_value = mapped.replace("Cash-back Depot", "Reverse Vending Machine")
        assert cli.lookup(["--search", "RVM"])["results"][0]["point_type"] == "Reverse Vending Machine"
        fetch.return_value = mapped.replace("Cash-back Depot", "Drop &amp; Go Pod")
        pod, = cli.lookup(["--search", "‘Drōp–and–Go’"])["results"]
        assert pod["point_type"] == "Drop & Go Pod"
        assert (pod["longitude"], pod["latitude"]) == (149.1, -35.2)
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main([]) == 0
        assert "Map longitude 149.1 latitude -35.2" in out.getvalue()
        assert cli.lookup(["--search", "drop & go"])["results"] == [pod]
        assert cli.lookup(["--bbox", "149,-36,149.1,-35.2"])["results"] == [pod]
        assert cli.lookup(["--bbox", "150,-36,151,-35"])["error"]["code"] == 2
        for box, code in (("bad", 2), ("149,-36,150,-35", 0)):
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main(["--format=geojson", "--bbox", box]) == code
            doc = json.loads(out.getvalue())
            if not code:
                assert doc["type"] == "FeatureCollection" and doc["meta"]["returned"] == 1
                assert doc["features"][0]["geometry"] == {"type": "Point", "coordinates": [149.1, -35.2]}
                assert doc["features"][0]["properties"] == pod
            else:
                assert doc["error"]["code"] == code
        fetch.return_value = INDEX
        assert cli.lookup(["--format", "geojson"])["error"]["code"] == 6
        for bad in (INDEX.replace("<main", "<link rel = next href='?page=2'><main"),
                    INDEX.replace("<main", '<link rel="alternate NEXT" href="?page=2"><main'),
                    INDEX.replace("<main", "<link rel='alternate&#32;next' href='?page=2'><main"),
                    INDEX.replace("<main", "<link href='?page=2' rel=next/><main"),
                    INDEX[:-7], INDEX.replace("474", "475", 1), INDEX.replace(SAMPLE["marker"], ""),
                    INDEX.replace("<main", '<link rel="next"><main'), INDEX.replace("Mitchell", "Test", 1)):
            fetch.return_value = bad
            assert cli.lookup([])["error"]["code"] == 6
        extra = SAMPLE["card"].replace("474", "476").replace("location-name", "new")
        pin = SAMPLE["marker"].replace("474", "476")
        fetch.return_value = INDEX.replace(SAMPLE["card"], extra + SAMPLE["card"]).replace(
            SAMPLE["marker"], SAMPLE["marker"] + pin)
        doc = cli.lookup([])
        assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
        assert doc["results"][0]["slug"] == "mitchell"
        assert "Mitchell" in doc["meta"]["skipped"][0]
        pin = SAMPLE["marker"].replace("474", "476").replace("Mitchell", "Badpin")
        fetch.return_value = mapped.replace("</main>", pin + "</main>")
        doc = cli.lookup([])
        assert doc["meta"]["skipped_count"] == 1 and "Badpin" in doc["meta"]["skipped"][0]
        assert doc["meta"]["total"] == 2 and doc["results"][0]["name"] == "Mitchell"
        assert cli.lookup(["--search", "Badpin"])["error"]["code"] == 6
        card = SAMPLE["card"].replace("474", "476").replace("Mitchell", "Badpin").replace("mitchell/", "badpin/")
        bad_pin = pin.replace("mitchell/", "badpin/").replace(
            'class="marker"', 'class="marker" data-lat="NaN" data-lng="149"')
        fetch.return_value = mapped.replace(SAMPLE["card"], SAMPLE["card"] + card).replace(
            "</main>", bad_pin + "</main>")
        doc = cli.lookup([])
        assert [r["name"] for r in doc["results"]] == ["Mitchell", "Badpin"]
        assert doc["meta"]["partial"] and "Badpin" in doc["meta"]["coordinate_issues"][0]
        assert doc["results"][1]["longitude"] is None and doc["results"][1]["latitude"] is None
        doc = cli.lookup(["--bbox", "149,-36,150,-35"])
        assert doc["meta"]["skipped_count"] == 1 and "Badpin" in doc["meta"]["skipped"][0]
        assert doc["results"][0]["name"] == "Mitchell"
        fetch.side_effect = [mapped.replace("-35.2", "invalid"), DETAIL]
        assert cli.lookup(point)["results"][0]["notes"] == "Sample notice."
        fetch.side_effect = None
        def copies(field):
            return "".join(SAMPLE[field].replace("474", n).replace("mitchell/", "point-" + n + "/")
                           for n in ("474", "475", "476"))

        for replacement, kept in (("TBC", ["point-475", "point-476"]), ("475", ["point-476"])):
            pins = copies("marker").replace('data-id="474"', f'data-id="{replacement}"', 1)
            fetch.return_value = INDEX.replace(SAMPLE["card"], copies("card")).replace(SAMPLE["marker"], pins)
            doc = cli.lookup([])
            assert [r["slug"] for r in doc["results"]] == kept
            assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 3 - len(kept)
            assert doc["meta"]["total"] == 3
        stamp = '<meta property="article:modified_time" content="2020-01-01T10:00:00+00:00">'
        dated = DETAIL.replace("<main", stamp + "<main")
        fetch.side_effect = [INDEX, dated]
        doc = cli.lookup(point)
        assert doc["meta"]["latest_data"].startswith("2020") and doc["results"][0]["revision_over_one_year"]
        for a, b in (("2020", "2099"), ("post-474", "post-476"), ("83 Grimwade", "5 Missing"),
                     ("Christmas Day", "Good Friday"), ("Closed", ""), ("Closed", "99:00 am"),
                     ("Closed", "<s>Closed</s>"), ("Sample", "&#xfffd;"), ('id="notes"', 'id="notes" hidden'),
                     ("<article", "<article hidden"), ("</article>", "<p>Other notice</p></article>")):
            fetch.side_effect = [INDEX, dated.replace(a, b)]
            assert cli.lookup(point)["error"]["code"] == 6
        for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = [INDEX, exc]
            assert cli.lookup(point)["error"]["code"] == code


if __name__ == "__main__":
    page = INDEX.replace(SAMPLE["card"], "").replace(SAMPLE["marker"], "")
    with patch.object(cli, "fetch", return_value=page):
        assert cli.lookup([])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(INDEX.encode(), "text/html", cli.TERMS)):
        assert cli.lookup([])["error"]["code"] == 6
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    report["checks"].append("directory_and_hours")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
