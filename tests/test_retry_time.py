"""A source that is down can say how long to wait. No skill may drop that, in either output form."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
POINT = ("--lat", "-41.29", "--lon", "174.77")
COMMANDS = {
    "class4-grants-nz": ("society-websites", "--limit", "1"),
    "geonet-nz": ("quakes",),
    "gns-hazards-nz": ("events", "--year", "2023"),
    "medsafe-medicines-nz": ("search", "olanzapine"),
    "medsafe-recalls-nz": ("medicine", "olanzapine"),
    "nz-climate-history": ("daily", "--station", "NZM00093110", "--from", "2024-01-01", "--to", "2024-01-05"),
    "nz-fire-hotspots": ("detections",),
    "nz-fire-season": ("status", *POINT),
    "nz-food-recalls": ("latest",),
    "nz-grants": ("class4", "--limit", "1"),
    "nz-hazard-layers": ("at", *POINT),
    "nz-land-layers": ("point", *POINT),
    "nz-point-weather": ("forecast", *POINT),
    "nz-product-recalls": ("search", "heater"),
    "nz-satellite-greenness": ("compare-years", *POINT, "--years", "1"),
    "nz-satellite-long-history": ("latest", *POINT),
    "nz-satellite-radar": ("latest", *POINT),
    "nz-stac": ("point", *POINT, "--collection", "elevation:new-zealand/new-zealand/dem_1m/2193"),
    "pharmac-schedule-nz": ("search", "olanzapine"),
}
MIXED_COMMANDS = {  # commands that read a 404 as "no such file"
    "nz-climate-history": ("hourly", "--station", "NZM00093110", "--from", "2024-01-03", "--to", "2024-01-04"),
    "nz-product-recalls": ("recall", "heater"),
}
RUN = """
import io, runpy, sys, urllib.error, urllib.request
def down(self, request, *args, **kwargs):
    url = getattr(request, "full_url", request)
    raise urllib.error.HTTPError(url, STATUS, "busy", {"Retry-After": "417"}, io.BytesIO(b""))
urllib.request.OpenerDirector.open = down
sys.argv = sys.argv[1:]
sys.path.insert(0, sys.argv[0].rsplit("/", 1)[0])
runpy.run_path(sys.argv[0], run_name="__main__")
"""


# The source asks for a wait, then the retry through the proxy fails some other way.
MIXED = """
import email.message, io, runpy, sys, time, urllib.error, urllib.request, urllib.response
seen = set()
clock, late = time.monotonic, [0]
time.monotonic = lambda: clock() + late[0]
def reply(self, request, *args, **kwargs):
    url = getattr(request, "full_url", request)
    if url not in seen:
        seen.add(url)
        raise urllib.error.HTTPError(url, 429, "busy", {"Retry-After": "417"}, io.BytesIO(b""))
    if "LATER" == "expired":  # the retry answers after the wait is over
        late[0] += 418
    if "LATER" in ("404", "expired"):
        raise urllib.error.HTTPError(url, 404, "missing", {}, io.BytesIO(b""))
    headers = email.message.Message()
    if "LATER" == "error-json":
        headers["Content-Type"] = "application/json"
        return urllib.response.addinfourl(io.BytesIO(b'{"error": {"code": 500, "message": "layer not found"}}'), headers, url, 200)
    if "LATER" == "cut-json":
        headers["Content-Type"] = "application/json"
        return urllib.response.addinfourl(io.BytesIO(b'{"features":'), headers, url, 200)
    if "LATER" == "odd-json":
        headers["Content-Type"] = "application/json"
        return urllib.response.addinfourl(io.BytesIO(b'{"unexpected": true}'), headers, url, 200)
    if "LATER" == "empty-csv":  # the lookup before the file answers as usual
        body = b"latitude,longitude,acq_date,acq_time,satellite,confidence,frp,daynight,bright_ti4\\n" if ".csv" in url else b'{"success": true, "result": {}}'
        return urllib.response.addinfourl(io.BytesIO(body), headers, url, 200)
    headers["Content-Encoding"] = "gzip"
    return urllib.response.addinfourl(io.BytesIO(bytes.fromhex("1f8b0800000000000003ab")), headers, url, 200)
urllib.request.OpenerDirector.open = reply
sys.argv = sys.argv[1:]
sys.path.insert(0, sys.argv[0].rsplit("/", 1)[0])
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def clean_copy(skill, home):
    """The skill without answers it saved earlier, which would hide the failure."""
    ignore = shutil.ignore_patterns(".cache", "__pycache__")
    for part in ("lib", f"skills/{skill}"):
        shutil.copytree(ROOT / part, pathlib.Path(home, part), ignore=ignore)
    return str(pathlib.Path(home, "skills", skill, "scripts/cli.py"))


def waits(value):
    """Every retry_after in a JSON answer, however deep."""
    if isinstance(value, dict):
        yield from (v for k, v in value.items() if k == "retry_after")
        value = list(value.values())
    for item in value if isinstance(value, list) else ():
        yield from waits(item)


class RetryTime(unittest.TestCase):
    def mixed(self, skill, later):
        with tempfile.TemporaryDirectory() as home:
            return subprocess.run(
                [sys.executable, "-c", MIXED.replace("LATER", later), clean_copy(skill, home), *MIXED_COMMANDS.get(skill, COMMANDS[skill]), "--json"],
                capture_output=True, text=True, timeout=60, check=False, cwd=home,
                env={**os.environ, "HOME": home, "XDG_CACHE_HOME": home, "FETCH_PROXY": "http://proxy.example:8080", "PROXY_RETRIES": "1"})

    def test_the_wait_is_shown_as_text_and_as_json(self):
        def ask(case):
            skill, status, extra = case
            with tempfile.TemporaryDirectory() as home:
                env = {k: v for k, v in os.environ.items() if k not in ("FETCH_PROXY", "HTTPS_PROXY", "https_proxy")}
                done = subprocess.run(
                    [sys.executable, "-c", RUN.replace("STATUS", str(status)), clean_copy(skill, home), *COMMANDS[skill], *extra],
                    capture_output=True, text=True, timeout=60, check=False, cwd=home,
                    env={**env, "HOME": home, "XDG_CACHE_HOME": home})
            return case, done

        cases = [(skill, status, extra) for skill in COMMANDS for status in (403, 429, 503) for extra in ((), ("--json",))]
        with ThreadPoolExecutor(4) as pool:
            for case, done in pool.map(ask, cases):
                with self.subTest(case=case):
                    self.assertEqual(done.returncode, 5 if case[1] == 503 else 4, done.stdout + done.stderr)
                    self.assertIn("417", done.stdout + done.stderr)
                    self.assertNotIn("(retry after: 417) (retry", done.stderr)
                    if case[2]:  # a program reads the wait from its own field, not out of the message
                        self.assertIn("417", waits(json.loads(done.stdout or done.stderr)))


    def test_a_different_failure_on_the_retry_keeps_the_wait(self):
        """Regression: 429 with a wait, then a 404 or a corrupt reply, was called missing or lost the wait."""
        def ask(case):
            return case, self.mixed(*case)

        with ThreadPoolExecutor(4) as pool:
            for case, done in pool.map(ask, [(skill, later) for skill in COMMANDS for later in ("404", "gzip")]):
                with self.subTest(case=case):
                    self.assertIn(done.returncode, (4, 5, 6), done.stdout + done.stderr)
                    self.assertIn("417", waits(json.loads(done.stdout or done.stderr)), done.stdout + done.stderr)

    def test_a_wait_that_is_over_does_not_turn_a_404_into_a_missing_file(self):
        """Regression: once the wait had run out, the 404 on the retry was read as "no such notice"."""
        for skill in ("gns-hazards-nz", "nz-climate-history", "nz-product-recalls"):
            with self.subTest(skill=skill):
                done = self.mixed(skill, "expired")
                said = done.stdout + done.stderr
                self.assertEqual(done.returncode, 5, said)
                self.assertNotRegex(said, "not found|not_found|has no hourly file|has no notice page")

    def test_a_reply_that_makes_no_sense_keeps_the_wait(self):
        """Regression: the reply was read after the attempts were over, and the wait was gone by then."""
        with ThreadPoolExecutor(4) as pool:
            answers = list(pool.map(lambda skill: (skill, self.mixed(skill, "cut-json")), COMMANDS))
        for skill, done in answers:
            with self.subTest(skill=skill):
                self.assertIn("417", waits(json.loads(done.stdout or done.stderr)), done.stdout + done.stderr)

    def test_an_error_inside_a_good_reply_keeps_the_wait(self):
        """The map services send their errors with status 200."""
        for skill in ("gns-hazards-nz", "nz-fire-season", "nz-hazard-layers", "nz-land-layers"):
            with self.subTest(skill=skill):
                done = self.mixed(skill, "error-json")
                said = done.stdout + done.stderr
                self.assertIn("417", waits(json.loads(done.stdout or done.stderr)), said)
                self.assertNotIn('"not_found"', said)

    def test_a_well_formed_reply_of_the_wrong_kind_keeps_the_wait(self):
        """Regression: only a few of the checks on a reply's contents passed the wait on."""
        with ThreadPoolExecutor(4) as pool:
            answers = list(pool.map(lambda skill: (skill, self.mixed(skill, "odd-json")), COMMANDS))
        for skill, done in answers:
            with self.subTest(skill=skill):
                self.assertNotEqual(done.returncode, 0, done.stdout)
                self.assertIn("417", waits(json.loads(done.stdout or done.stderr)), done.stdout + done.stderr)

    def test_a_table_that_cannot_be_used_keeps_the_wait(self):
        """Regression: the grants files and the fire feeds dropped it when the file was cut off, empty or out of date."""
        with mock.patch.dict(COMMANDS, {"class4-grants-nz": ("preview", "--limit", "1")}):
            for skill in ("class4-grants-nz", "nz-fire-hotspots", "nz-grants"):
                with self.subTest(skill=skill):
                    done = self.mixed(skill, "empty-csv")
                    said = done.stdout + done.stderr
                    self.assertIn(done.returncode, (5, 6), said)
                    answer = json.loads(done.stdout or done.stderr)
                    self.assertIn("417", waits(answer), said)
                    for gap in answer.get("meta", {}).get("satellites_not_checked", []):
                        self.assertEqual(gap["retry_after"], "417", said)

    def test_the_wait_belongs_to_the_reply_that_failed(self):
        """Regression: later replies were fetched before the first was checked, and an outage page sent as a success lost its wait."""
        hourly = ("hourly", "--station", "NZM00093891", "--from", "2025-12-31", "--to", "2026-01-02")
        good_year = "open('skills/nz-climate-history/tests/fixtures/hourly-dunedin.psv', 'rb').read()"
        zone = '{"features": [{"attributes": {"Name": "A", "Zone_": "Z", "District": "B", "Region": "C", "SEASON": "Unavailable", "LAST_UPDATED": 1}}]}'
        cases = (  # skill, command, what the refused address then sends, what any other sends, exit code, named in the answer
            ("nz-fire-season", COMMANDS["nz-fire-season"], repr(zone.encode()), """b'{"features": []}'""", 6, "Unavailable"),
            ("nz-climate-history", hourly, "b'down for maintenance'", good_year, 6, "_2025.psv"),
            ("nz-climate-history", hourly, "b'down for maintenance'", "None", 6, "_2025.psv"),
            ("class4-grants-nz", ("preview", "--limit", "1"), "b'<html>Service temporarily unavailable</html>'", "b''", 4, "HTML"),
            ("nz-grants", ("class4", "--limit", "1"), "b'<html>Service temporarily unavailable</html>'", "b''", 4, "blocked"),
        )
        script = MIXED[:MIXED.index("    if url not in seen:")] + """    if not seen or url in seen:
        if url not in seen:
            seen.add(url)
            raise urllib.error.HTTPError(url, 429, "busy", {"Retry-After": "417"}, io.BytesIO(b""))
        body = FIRST
    else:
        body = OTHER
    if body is None:
        raise urllib.error.HTTPError(url, 503, "down", {}, io.BytesIO(b""))
    return urllib.response.addinfourl(io.BytesIO(body), email.message.Message(), url, 200)
""" + MIXED[MIXED.index("urllib.request.OpenerDirector.open = reply"):]
        for skill, argv, first, other, code, named in cases:
            with self.subTest(skill=skill, other=other), mock.patch.dict(globals(), MIXED=script.replace("FIRST", first).replace("OTHER", other)), \
                    mock.patch.dict(MIXED_COMMANDS, {skill: argv}):
                done = self.mixed(skill, "")
                said = done.stdout + done.stderr
                self.assertEqual(done.returncode, code, said)
                self.assertIn(named, said)
                self.assertIn("417", waits(json.loads(done.stdout or done.stderr)), said)

    def test_a_waiting_page_sent_as_a_success_keeps_its_wait(self):
        """Regression: only error replies were asked for a wait, so the 404 after a waiting page read as a missing file."""
        page = """        headers = email.message.Message()
        headers["Retry-After"], headers["Content-Type"] = "417", "text/html"
        return urllib.response.addinfourl(io.BytesIO(b"<html><title>Just a moment...</title>cf-chl</html>"), headers, url, 200)
"""
        refusal = '        raise urllib.error.HTTPError(url, 429, "busy", {"Retry-After": "417"}, io.BytesIO(b""))\n'
        self.assertIn(refusal, MIXED)
        with mock.patch.dict(globals(), MIXED=MIXED.replace(refusal, page)):
            done = self.mixed("gns-hazards-nz", "404")
        said = done.stdout + done.stderr
        self.assertIn("417", waits(json.loads(done.stdout or done.stderr)), said)
        self.assertNotIn("not_found", said)


if __name__ == "__main__":
    unittest.main()
