#!/usr/bin/env python3
"""Offline contract and parser tests for nz-hazard-layers."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
import cli  # noqa: E402
import layers as registry  # noqa: E402
from contract_test import audit_skill  # noqa: E402

FIXTURE = json.loads((SKILL / "tests" / "fixtures" / "map-answers.json").read_text(encoding="utf-8"))
NAMES = {row["url"]: row["expect"] for row in registry.LAYERS} | {
    registry.TSUNAMI: "Aotearoa_Tsunami_Evacuation_Zones", registry.FAULT_TRACES: "1:250 000 Active Faults",
    registry.FAULT_AVOIDANCE: "Fault Avoidance Zones", registry.FAULT_AWARENESS: "Fault Awareness Areas"}
CCC_FLOOD = next(row for row in registry.LAYERS if row["publisher"] == "Christchurch City Council")
HORIZONS_FLOOD = next(row for row in registry.LAYERS if row["layer"].startswith("Modelled flood extent"))
WELLINGTON_LIQUEFACTION = next(row for row in registry.LAYERS if row["region"] == "Wellington" and row["hazard"] == "liquefaction")


def no_answer(message="timed out"):
    failure = cli.nzfetch.FetchError(message)
    failure.no_answer = True
    return failure


def http_error(status, retry_after=None):
    failure = cli.nzfetch.FetchError(f"HTTP {status}")
    failure.status, failure.retry_after = status, retry_after
    return failure


ZONE = [{"fault_name": "Wellington Fault", "fault_complexity": "Well defined", "certainty": "Definite", "ri_class": "I", "report": None, "councilsitelink": None}]


class HazardLayers(unittest.TestCase):
    def setUp(self):
        self.requests = []

    def run_cli(self, *argv, region="Wellington Region", district="Lower Hutt City", at=None, names=None, extra=None):
        """Run main() offline. `at` maps a layer URL to its rows, a count, or an exception."""
        answers = {registry.REGIONS: [{"REGC2025_V1_00_NAME": region}], registry.DISTRICTS: [{"TA2025_V1_00_NAME": district}],
                   registry.FAULT_COVERAGE: [{"label": "High-res available"}], registry.TSUNAMI: FIXTURE["tsunami_petone"], **(at or {})}

        def fetch(url, **_kwargs):
            base, _, query = url.partition("?")
            self.requests.append(url)
            layer = base.removesuffix("/query")
            answer = answers.get(layer, [])
            if isinstance(answer, Exception):
                raise answer
            if not base.endswith("/query"):
                return {"name": (names or NAMES)[layer], "editingInfo": {"dataLastEditDate": 1791158400000}}
            if "returnCountOnly" in query:
                return {"count": answer if isinstance(answer, int) else len(answer)}
            wanted = urllib.parse.parse_qs(query)["outFields"][0].split(",")
            return {"features": [{"attributes": {k: v for k, v in row.items() if k in wanted}} for row in answer], **(extra or {})}

        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_json", side_effect=fetch), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def at(self, hazard, **kwargs):
        argv = ["at", "--lat", "-41.227", "--lon", "174.873", "--json"] + (["--hazard", hazard] if hazard else [])
        code, out, _ = self.run_cli(*argv, **kwargs)
        payload = json.loads(out)
        self.assertEqual(code, payload.get("error", {}).get("code", 0))
        return payload

    def test_every_result_has_an_allowed_status_and_provenance(self):
        payload = self.at(None)
        self.assertEqual({row["hazard"] for row in payload["results"]}, set(registry.HAZARDS))
        for row in payload["results"]:
            self.assertIn(row["result"], (cli.MAPPED, cli.NOT_MAPPED, cli.NO_MAP))
            self.assertTrue(row["reason"])
            if row["layer"]:
                self.assertTrue(row["source_url"] and row["layer_url"] and row["date"] and row["licence"] and row["publisher"])

    def test_never_says_no_hazard_or_gives_an_overall_rating(self):
        for region, district in (("Wellington Region", "Lower Hutt City"), ("West Coast Region", "Westland District")):
            for extra in ((), ("--json",)):
                _, out, _ = self.run_cli("at", "--lat", "-41.2", "--lon", "174.8", *extra, region=region, district=district, at={registry.TSUNAMI: []})
                for phrase in ("no hazard", "no risk", "low risk", "is safe.", "overall", "score"):
                    self.assertNotIn(phrase, out.lower().replace("none of these says a place is safe.", ""))

    def test_overlapping_tsunami_zones_use_the_evacuation_zone(self):
        """Petone returns "Inland, you do not need to evacuate" first and ORANGE second."""
        row = self.at("tsunami")["results"][0]
        self.assertEqual((row["result"], [e["zone"] for e in row["entries"]]), (cli.MAPPED, ["Orange"]))
        self.assertNotIn("do not need to evacuate", json.dumps(row))
        self.assertIn("Inland", row["reason"])

    def test_tsunami_not_yet_defined_beats_inland(self):
        """Nelson-Tasman labels an undefined area "Inland"."""
        row = self.at("tsunami", at={registry.TSUNAMI: FIXTURE["tsunami_nelson_undefined"]})["results"][0]
        self.assertEqual(row["result"], cli.NO_MAP)

    def test_tsunami_inland_offshore_empty_and_new_zone(self):
        inland, marine = FIXTURE["tsunami_petone"][0], FIXTURE["tsunami_marine"][0]
        for rows, expected in (([inland], cli.NOT_MAPPED), ([marine, inland], cli.NOT_MAPPED), ([marine], cli.NO_MAP), ([], cli.NO_MAP)):
            self.assertEqual(self.at("tsunami", at={registry.TSUNAMI: rows})["results"][0]["result"], expected)
        payload = self.at("tsunami", at={registry.TSUNAMI: [{**inland, "Zones": "Teal"}]})
        self.assertEqual(payload["error"]["code"], 6)

    def test_empty_layer_with_unknown_extent_is_no_map_found(self):
        rows = {r["layer"]: r for r in self.at("landslide")["results"]}
        self.assertEqual(rows["Slope failure in an earthquake"]["result"], cli.NO_MAP)

    def test_empty_layer_that_covers_the_region_is_not_mapped_here(self):
        self.assertEqual(self.at("liquefaction")["results"][0]["result"], cli.NOT_MAPPED)

    def test_low_category_is_shown_not_judged(self):
        row = self.at("liquefaction", at={WELLINGTON_LIQUEFACTION["url"]: [{"Liquefaction": "Low", "Simplified": " ", "Source": "QMap"}]})["results"][0]
        self.assertEqual((row["result"], row["entries"]), (cli.MAPPED, [{"category": "Low", "geology_source": "QMap"}]))

    def test_unmodelled_areas_are_not_reported_as_covered(self):
        cases = ((CCC_FLOOD, "Canterbury Region", "Christchurch City", 1, cli.NO_MAP), (CCC_FLOOD, "Canterbury Region", "Christchurch City", 0, cli.NOT_MAPPED),
                 (HORIZONS_FLOOD, "Manawatū-Whanganui Region", "Manawatu District", 0, cli.NO_MAP),
                 (HORIZONS_FLOOD, "Manawatū-Whanganui Region", "Manawatu District", 1, cli.NOT_MAPPED))
        for layer, region, district, count, expected in cases:
            with self.subTest(layer=layer["layer"], count=count):
                payload = self.at("flood", region=region, district=district, at={layer["covers"][1]: count})
                self.assertEqual(payload["results"][0]["result"], expected)

    def test_christchurch_map_is_not_used_outside_the_city(self):
        """The unmodelled-area polygons stop at the city, so Timaru would look modelled."""
        payload = self.at("flood", region="Canterbury Region", district="Timaru District")
        self.assertEqual([(r["layer"], r["result"]) for r in payload["results"]], [(None, cli.NO_MAP)])
        self.assertFalse(any(CCC_FLOOD["url"] in url for url in self.requests))

    def test_fault_coverage_label_decides_between_not_mapped_and_no_map(self):
        """The coverage layer has polygons for both states; counting any hit as a gap is wrong."""
        for label, traces, zones in (("High-res available", cli.NOT_MAPPED, cli.NOT_MAPPED), ("No high-res data yet", cli.NOT_MAPPED, cli.NO_MAP),
                                     ("No data coming", cli.NO_MAP, cli.NO_MAP)):
            rows = self.at("fault", at={registry.FAULT_COVERAGE: [{"label": label}]})["results"]
            self.assertEqual([r["result"] for r in rows], [traces, zones, zones], label)
        self.assertEqual(self.at("fault", at={registry.FAULT_COVERAGE: [{"label": "Maybe"}]})["error"]["code"], 6)

    def test_fault_results_carry_the_non_commercial_licence(self):
        for row in self.at("fault")["results"]:
            self.assertIn("Non-commercial", row["licence"])

    def test_one_failed_map_makes_the_answer_partial_not_empty(self):
        payload = self.at(None, at={registry.TSUNAMI: cli.nzfetch.FetchError("timed out")})
        self.assertTrue(payload["meta"]["partial"])
        self.assertEqual(payload["meta"]["could_not_check"][0]["hazard"], "tsunami")
        self.assertNotIn("tsunami", {row["hazard"] for row in payload["results"]})
        _, out, _ = self.run_cli("at", "--lat", "-41.2", "--lon", "174.8", at={registry.TSUNAMI: cli.nzfetch.FetchError("timed out")})
        self.assertIn("PARTIAL ANSWER", out)

    def test_a_dead_server_is_tried_twice(self):
        wellington = {row["url"]: no_answer() for row in registry.LAYERS if row["region"] == "Wellington"}
        payload = self.at(None, at=wellington)
        self.assertEqual(len(payload["meta"]["could_not_check"]), 4)
        self.assertEqual(sum("mapping.gw.govt.nz" in url for url in self.requests), 2)

    def test_total_failure_and_blocked_are_errors(self):
        self.assertEqual(self.at("tsunami", at={registry.TSUNAMI: cli.nzfetch.Blocked("403")})["error"]["code"], 4)

    def test_a_failed_council_lookup_does_not_hide_the_national_maps(self):
        """Regression: the national fault and tsunami maps were thrown away because the council was not known."""
        trace = [{"name": "Wellington Fault", "acc": "Accurate", "slip_type": "dextral", "slip_rate": "5", "rec_interval": "I", "last_event": None}]
        for lookup in (registry.REGIONS, registry.DISTRICTS):
            with self.subTest(lookup=lookup):
                payload = self.at("fault", at={lookup: http_error(503, "90"), registry.FAULT_TRACES: trace})
                self.assertIn(cli.MAPPED, [row["result"] for row in payload["results"] if row["layer_url"] == registry.FAULT_TRACES])
                self.assertEqual([gap["retry_after"] for gap in payload["meta"]["council_lookup_failed"]], ["90"])
        payload = self.at(None, at={registry.REGIONS: http_error(503, "90")})
        gaps = {gap["hazard"]: gap for gap in payload["meta"]["could_not_check"]}
        self.assertIn("flood", gaps)
        self.assertTrue(payload["meta"]["partial"])
        self.assertEqual((gaps["flood"]["code"], gaps["flood"]["retry_after"], gaps["flood"]["layer_url"]), (5, "90", None))
        # No gap may also be reported as "this skill has no map", which would be a different claim.
        self.assertFalse({row["hazard"] for row in payload["results"] if row["result"] == cli.NO_MAP} & set(gaps))
        # With nothing else to ask, it is still an error.
        payload = self.at("flood", at={registry.REGIONS: http_error(503, "90")})
        self.assertEqual((payload["error"]["code"], payload["error"]["retry_after"]), (5, "90"))

    def test_mixed_failures_keep_every_cause_and_the_retry_time(self):
        """Regression: the first map's message went out with the last map's code, and the retry time was lost."""
        limited, down = cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), cli.nzfetch.FetchError("HTTP 503")
        payload = self.at("fault", at={registry.FAULT_TRACES: limited, registry.FAULT_AVOIDANCE: down, registry.FAULT_AWARENESS: down})
        self.assertEqual((payload["error"]["code"], payload["error"]["retry_after"]), (4, "120"))
        self.assertIn("429", payload["error"]["message"])
        self.assertIn("503", payload["error"]["message"])
        gaps = {gap["layer_url"]: gap for gap in payload["meta"]["could_not_check"]}
        self.assertEqual({url: gap["code"] for url, gap in gaps.items()}, {registry.FAULT_TRACES: 4, registry.FAULT_AVOIDANCE: 5, registry.FAULT_AWARENESS: 5})
        self.assertEqual(gaps[payload["meta"]["source_url"]]["retry_after"], "120")
        # The same detail is kept when another map did answer.
        payload = self.at("fault", at={registry.FAULT_TRACES: limited})
        self.assertEqual([gap.get("retry_after") for gap in payload["meta"]["could_not_check"]], ["120"])
        _, out, _ = self.run_cli("at", "--lat", "-41.2", "--lon", "174.8", "--hazard", "fault", at={registry.FAULT_TRACES: http_error(503, "780")})
        self.assertIn("HTTP 503 (retry after: 780)", out)

    def test_a_wait_stays_with_the_address_that_asked_for_it(self):
        """Regression: the region lookup's plain 503 was given the wait the district lookup asked for."""
        class Opener:
            def open(self, request, timeout=None):
                region = request.full_url.startswith(registry.REGIONS)
                raise urllib.error.HTTPError(request.full_url, 503 if region else 429, "busy", {} if region else {"Retry-After": "120"}, io.BytesIO(b""))

        out = io.StringIO()
        with mock.patch.dict(os.environ), mock.patch.object(cli.nzfetch.urllib.request, "build_opener", lambda *_: Opener()), contextlib.redirect_stdout(out):
            os.environ.pop("FETCH_PROXY", None)
            code = cli.main(["at", "--lat", "-43.53", "--lon", "172.63", "--hazard", "flood", "--json"])
        payload = json.loads(out.getvalue())
        # The error is about the whole command, which asks both lookups again; each lookup keeps only its own wait.
        self.assertEqual((code, payload["error"].get("retry_after"), payload["meta"]["source_url"].partition("/query")[0]), (4, "120", registry.DISTRICTS), payload)
        self.assertEqual([gap.get("retry_after") for gap in payload["meta"]["could_not_check"]], [None])
        self.assertEqual({gap["source_url"].partition("/query")[0]: gap.get("retry_after") for gap in payload["meta"]["council_lookup_failed"]},
                         {registry.REGIONS: None, registry.DISTRICTS: "120"})

    def test_a_wait_from_a_council_lookup_is_never_lost(self):
        """Regression: a plain region outage hid the 300 seconds the district lookup asked for."""
        down = {registry.REGIONS: http_error(503), registry.DISTRICTS: http_error(503, "300")}
        payload = self.at("flood", at=down)
        self.assertEqual((payload["error"]["code"], payload["error"]["retry_after"]), (5, "300"))
        self.assertIn("Council district lookup", payload["error"]["message"])
        for hazard in ("flood", "tsunami"):  # every map failed, then only the council maps
            code, out, err = self.run_cli("at", "--lat", "-41.2", "--lon", "174.8", "--hazard", hazard, at=down)
            self.assertEqual(code, 5 if hazard == "flood" else 0)
            self.assertIn("retry after: 300", out + err)

    def test_a_missing_layer_does_not_hide_another_map_on_the_same_server(self):
        """Regression: one fault layer's failure stopped the others being asked, or threw away a zone already found."""
        layers = (registry.FAULT_TRACES, registry.FAULT_AVOIDANCE, registry.FAULT_AWARENESS)
        trace = [{"name": "Wellington Fault", "acc": "Accurate", "slip_type": "dextral", "slip_rate": "5", "rec_interval": "I", "last_event": None}]
        for failure in (http_error(404), http_error(503, "780"), cli.nzfetch.FetchError("invalid JSON"), no_answer()):
            for broken in layers:
                with self.subTest(failure=str(failure), broken=broken):
                    answers = {url: trace if url == registry.FAULT_TRACES else ZONE for url in layers} | {broken: failure}
                    payload = self.at("fault", at=answers)
                    self.assertEqual({row["layer_url"]: row["result"] for row in payload["results"]}, {url: cli.MAPPED for url in layers if url != broken})
                    self.assertEqual([gap["source_url"] for gap in payload["meta"]["could_not_check"]], [broken])

    def test_a_dead_proxy_does_not_hide_a_map_the_server_would_give(self):
        """Regression: two rate-limited maps plus a refused proxy looked like a dead server, so a mapped fault was skipped."""
        rows = {registry.REGIONS: {"REGC2025_V1_00_NAME": "Wellington Region"}, registry.DISTRICTS: {"TA2025_V1_00_NAME": "Lower Hutt City"},
                registry.FAULT_AWARENESS: ZONE[0]}
        asked = []

        class Opener:
            def __init__(self, handlers):
                self.proxy = any(isinstance(handler, urllib.request.ProxyHandler) for handler in handlers)

            def open(self, request, timeout=None):
                if self.proxy:
                    raise urllib.error.URLError("connection refused")
                layer = request.full_url.partition("?")[0].removesuffix("/query")
                asked.append(layer)
                if layer in (registry.FAULT_TRACES, registry.FAULT_AVOIDANCE):
                    raise urllib.error.HTTPError(request.full_url, 429, "busy", {"Retry-After": "120"}, None)
                query = urllib.parse.parse_qs(request.full_url.partition("?")[2])
                body = {"features": [{"attributes": {name: rows[layer].get(name) for name in query["outFields"][0].split(",")}}]} \
                    if "outFields" in query else {"name": NAMES[layer]}
                reply = io.BytesIO(json.dumps(body).encode())
                reply.headers, reply.geturl, reply.status = {"Content-Type": "application/json"}, lambda: request.full_url, 200
                return reply

        out = io.StringIO()
        with mock.patch.dict(os.environ, {"FETCH_PROXY": "http://proxy.example:8080", "PROXY_RETRIES": "1"}), \
                mock.patch.object(cli.nzfetch.urllib.request, "build_opener", lambda *handlers: Opener(handlers)), contextlib.redirect_stdout(out):
            code = cli.main(["at", "--lat", "-41.227", "--lon", "174.873", "--hazard", "fault", "--json"])
        payload = json.loads(out.getvalue())
        self.assertEqual((code, [row["layer_url"] for row in payload["results"]]), (0, [registry.FAULT_AWARENESS]), payload)
        self.assertEqual([gap["retry_after"] for gap in payload["meta"]["could_not_check"]], ["120", "120"])
        self.assertIn(registry.FAULT_AWARENESS, asked)

    def test_stalled_maps_do_not_hide_one_that_works(self):
        """Regression: two maps that answered and then stalled made the whole server look dead."""
        answers = {registry.FAULT_AWARENESS: ZONE, registry.REGIONS: [{"REGC2025_V1_00_NAME": "Wellington Region"}],
                   registry.DISTRICTS: [{"TA2025_V1_00_NAME": "Lower Hutt City"}]}

        class Reply(io.BytesIO):
            headers, status, stalled = {"Content-Type": "application/json"}, 200, False

            def geturl(self):
                return self.url

            def read(self, *size):
                if self.stalled:
                    raise TimeoutError("timed out")
                return super().read(*size)

        class Opener:
            def open(self, request, timeout=None):
                layer, _, query = request.full_url.partition("?")
                layer, wanted = layer.removesuffix("/query"), urllib.parse.parse_qs(query).get("outFields", [""])[0].split(",")
                rows = [{"attributes": {name: row.get(name) for name in wanted}} for row in answers.get(layer, [])]
                reply = Reply(json.dumps({"features": rows} if wanted != [""] else {"name": NAMES[layer]}).encode())
                reply.url, reply.stalled = request.full_url, layer in (registry.FAULT_TRACES, registry.FAULT_AVOIDANCE)
                return reply

        out = io.StringIO()
        with mock.patch.dict(os.environ), mock.patch.object(cli.nzfetch.urllib.request, "build_opener", lambda *_: Opener()), contextlib.redirect_stdout(out):
            os.environ.pop("FETCH_PROXY", None)
            code = cli.main(["at", "--lat", "-41.227", "--lon", "174.873", "--hazard", "fault", "--json"])
        payload = json.loads(out.getvalue())
        self.assertEqual((code, [row["layer_url"] for row in payload["results"]]), (0, [registry.FAULT_AWARENESS]), payload)
        self.assertEqual(len(payload["meta"]["could_not_check"]), 2)

    def test_one_run_does_not_remember_the_last_ones_outage(self):
        self.at("fault", at={registry.FAULT_TRACES: no_answer(), registry.FAULT_AVOIDANCE: no_answer()})
        self.assertFalse(self.at("fault")["meta"]["partial"])

    def test_a_coverage_outage_never_hides_a_mapped_fault(self):
        """Regression: coverage was asked first, so its outage suppressed every fault map."""
        for failure in (http_error(502), cli.nzfetch.FetchError("invalid JSON"), no_answer()):
            with self.subTest(failure=str(failure)):
                payload = self.at("fault", at={registry.FAULT_COVERAGE: failure, registry.FAULT_AWARENESS: ZONE})
                self.assertEqual([(row["layer_url"], row["result"]) for row in payload["results"]], [(registry.FAULT_AWARENESS, cli.MAPPED)])
                # The empty maps stay unknown: without coverage nobody can say "not mapped here".
                self.assertEqual({gap["layer_url"]: gap["source_url"] for gap in payload["meta"]["could_not_check"]},
                                 {registry.FAULT_TRACES: registry.FAULT_COVERAGE, registry.FAULT_AVOIDANCE: registry.FAULT_COVERAGE})
                self.requests.clear()
        self.at("fault")
        self.assertEqual(sum(url.startswith(registry.FAULT_COVERAGE) for url in self.requests), 1)

    def test_errors_cite_the_layer_that_was_asked_for(self):
        """Regression: a coverage layer's outage was blamed on two maps that were never requested."""
        limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        payload = self.at("fault", at={registry.FAULT_COVERAGE: limited})
        self.assertEqual(payload["meta"]["source_url"], registry.FAULT_COVERAGE)
        self.assertEqual({gap["source_url"] for gap in payload["meta"]["could_not_check"]}, {registry.FAULT_COVERAGE})
        payload = self.at("fault", at={registry.FAULT_AWARENESS: limited})
        self.assertEqual(payload["meta"]["could_not_check"][0]["source_url"], registry.FAULT_AWARENESS)
        payload = self.at("fault", at={registry.FAULT_COVERAGE: [{"label": "New label"}]})
        self.assertEqual((payload["error"]["code"], payload["meta"]["source_url"]), (6, registry.FAULT_COVERAGE))
        payload = self.at("fault", at={registry.DISTRICTS: limited})
        self.assertEqual([gap["source_url"] for gap in payload["meta"]["council_lookup_failed"]], [registry.DISTRICTS])
        # The third check is skipped after two timeouts, and says it was not requested.
        payload = self.at("fault", at={registry.FAULT_TRACES: no_answer(), registry.FAULT_AVOIDANCE: no_answer()})
        self.assertEqual([gap.get("requested", True) for gap in payload["meta"]["could_not_check"]].count(False), 1)
        self.assertEqual(payload["meta"]["source_url"], registry.FAULT_TRACES)

    def test_renamed_layer_missing_field_or_partial_answer_is_refused(self):
        renamed = {**NAMES, registry.TSUNAMI: "Something else"}
        self.assertEqual(self.at("tsunami", names=renamed)["error"]["code"], 6)
        dropped = [{k: v for k, v in row.items() if k != "E_Action"} for row in FIXTURE["tsunami_petone"]]
        self.assertEqual(self.at("tsunami", at={registry.TSUNAMI: dropped})["error"]["code"], 6)
        self.assertEqual(self.at("tsunami", extra={"exceededTransferLimit": True})["error"]["code"], 6)

    def test_chathams_and_open_sea_still_answer(self):
        payload = self.at(None, region="Area Outside Region", district="Chatham Islands Territory")
        self.assertIsNone(payload["meta"]["region"])
        self.assertEqual({row["hazard"] for row in payload["results"]}, set(registry.HAZARDS))

    def test_bad_input_is_refused(self):
        for argv in (("at", "--lat", "174.8", "--lon", "-41.2"), ("at", "--lat", "nan", "--lon", "174"), ("at", "--lat", "-41", "--lon", "151"),
                     ("layers", "--region", "Atlantis"), ("at", "--lat", "-41", "--lon", "174", "--hazard", "volcano")):
            self.assertEqual(self.run_cli(*argv, "--json")[0], 2, argv)
        self.assertFalse(self.requests)

    def test_layer_list_is_complete_and_filters(self):
        _, out, _ = self.run_cli("layers", "--json")
        self.assertEqual(json.loads(out)["meta"]["count"], len(registry.LAYERS) + 4)
        _, out, _ = self.run_cli("layers", "--region", "manawatu-whanganui", "--hazard", "flood", "--json")
        self.assertEqual([row["layer"] for row in json.loads(out)["results"]], [HORIZONS_FLOOD["layer"]])

    def test_registry_never_asks_for_staff_or_owner_fields(self):
        for row in registry.LAYERS:
            self.assertFalse([f for f in row["fields"] if any(bad in f.lower() for bad in ("user", "owner", "valuation", "creat"))], row["layer"])


def main() -> int:
    result = audit_skill(SKILL)
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(HazardLayers))
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + outcome.testsRun
    result["checks"].append("hazard_layer_fixtures")
    result["errors"].extend(f"{case.id()}: {trace.strip().splitlines()[-1]}" for case, trace in outcome.failures + outcome.errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
