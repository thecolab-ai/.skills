#!/usr/bin/env python3
"""Check route, airport and pickup marker layouts without running site scripts."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def pages():
    shuttle = (Path(__file__).resolve().parents[1] / "tests/fixtures/shuttle.html").read_text(encoding="utf-8")
    marker = next(line for line in shuttle.splitlines() if line.startswith("['Sample"))
    points = [marker.replace("Sample", f"Sample {i}").replace("-41.20", f"-41.2{i:02}") for i in range(14)]
    routes = []
    airports = []
    for name, codes in cli.AIRPORTS.items():
        if name != "Wellington":
            routes.append(f'<a><div class="results-data-title text-center-xs">Wellington '
                          f'<i class="fa fa-exchange"></i>{name}</div>Flights Per Week <span>17</span>'
                          '<div>Approximate flight time</div><span>35 minutes</span></a>')
        airports.append(f'<div class="panel airport-locations"><i class="fa-info"></i>{name}<small>({codes})</small>')
        for key, value in [("Airport Address", "Example St"), ("Check in", "Terminal"),
                           ("Check-in Open", "1 hour prior to departure"), ("Directions", "Map")]:
            airports.append(f'<div class="location-item location-cell"><span class="text-uppercase">{key}</span>'
                            f'<br>{value}</div>')
        airports.append("</div>")
    return {"routes": "<html><h1>Flight Schedule for flights across NZ - Sounds Air</h1>" + "".join(routes) + "</html>",
            "airports": "<html><h1>Airport Guides - Sounds Air</h1>" + "".join(airports) + "</html>",
            "shuttle": shuttle.replace(marker, ",\n".join(points))}


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(list(args) + ([] if "--format" in args else ["--json"]))
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["source_url"] == cli.URLS[args[0]]
        assert data["meta"]["source_date"] is None and data["meta"]["paging_complete"]
    return code, data


def check_fixture():
    samples = pages()
    with patch.object(cli.nzfetch, "fetch_text") as fetch:
        for args in (("bad",), ("routes", "--format", "geojson"), ("shuttle", "--bbox", "174,-41,173,-42")):
            assert invoke(*args)[0] == 2 and not fetch.called
        for topic, sample in samples.items():
            fetch.return_value = sample
            code, result = invoke(topic)
            assert not code and result["meta"]["returned"] == len(result["results"])
            if topic == "routes":
                assert result["results"][0]["flights_per_week"] == 17
            elif topic == "airports":
                assert result["results"][-1]["codes"] == "NZWN / WLG"
            else:
                assert len(result["results"]) == 14 and "$12.00" in result["meta"]["conditions"][0]
                code, geo = invoke(topic, "--bbox", "174,-41.200,174.02,-41.19", "--format", "geojson")
                assert not code and geo["type"] == "FeatureCollection" and geo["meta"]["returned"] == 1
                assert geo["features"][0]["geometry"]["coordinates"] == [174.01, -41.2]
                assert "booked in advance" in geo["meta"]["conditions"][1]
                assert invoke(topic, "--bbox", "170,-42,171,-41")[0] == 2
            for bad in ("", sample[:-10], sample * 2, sample.replace("<html>", '<html><a rel="next">')):
                fetch.return_value = bad
                assert invoke(topic)[0] == 6
        for topic, before, after in (("routes", "17", "0"), ("routes", "minutes", "hours"),
                                     ("airports", "NZWN", "NZNS"), ("airports", "Check-in Open", "Closed"),
                                     ("shuttle", "174.01", "-41.23"), ("shuttle", "40 MINS", ""),
                                     ("shuttle", "Sample 1", "Other"), ("shuttle", "$12.00", "")):
            fetch.return_value = samples[topic].replace(before, after, 1)
            assert invoke(topic)[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, data = invoke("airports")
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: routes, terminals, pickup points, GeoJSON and failures")
    code, data = invoke("shuttle")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["total"] >= 14 and len(data["meta"]["conditions"]) == 2
    print("[PASS] live Picton shuttle pickup points, timing and fare")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
