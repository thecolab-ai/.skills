"""A changed or rejected reply must never be labelled an outage, because smoke tests skip outages.

Each skill's real CLI runs with only the socket layer replaced, so this covers the whole
path from the raw HTTP reply to the exit code (4 blocked, 5 unavailable, 6 changed).
"""
import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]

RUN = """
import email.message, io, runpy, socket, sys, urllib.error, urllib.request, urllib.response
kind, cli, *argv = sys.argv[1:]

def answer(self, request, data=None, timeout=None):
    url = request if isinstance(request, str) else request.full_url
    headers = email.message.Message()
    headers["Content-Type"] = "application/json"
    if kind.isdigit():
        raise urllib.error.HTTPError(url, int(kind), "x", headers, io.BytesIO(b""))
    if kind == "timeout":
        raise urllib.error.URLError(socket.timeout("timed out"))
    return urllib.response.addinfourl(io.BytesIO(kind.encode()), headers, url, 200)

urllib.request.OpenerDirector.open = answer
sys.argv = [cli, *argv]
sys.path.insert(0, cli.rsplit("/", 1)[0])
runpy.run_path(cli, run_name="__main__")
"""

POINT = ["--lat", "-36.87", "--lon", "174.77"]
# skill: (arguments, whether its first source is an ArcGIS layer)
SKILLS = {
    "flamingo-gbfs": (["vehicles", "--city", "auckland"], False),
    "gtfs-nz": (["routes", "--feed", "at"], False),
    "linz-data-service": (["features", "titles", *POINT], True),
    "nz-bin-days": (["next", "1 Example Street"], True),
    "nz-camping-dog-rules": (["dogs", *POINT], True),
    "nz-district-plan": (["zone", *POINT], True),
    "nz-house-prices": (["areas"], False),
    "nz-local-road-closures": (["closures"], True),
    "nz-place": (["address", "40 Gillies Avenue, Epsom"], True),
    "nz-schools": (["zone", *POINT], False),
    "nz-vehicle-register": (["fleet"], True),
    "port-of-auckland": (["arrivals", "--port", "auckland", "--max-age", "0"], False),
    "rental-bond-nz": (["bonds"], False),
}
CASES = {"404": 6, "410": 6, "400": 6, "408": 5, "500": 5, "503": 5, "timeout": 5, "403": 4}
ARCGIS_CASES = {
    "not json": 6, "[]": 6, "{}": 6, '{"features": [{"attributes": {}}]}': 6, '{"error": "no"}': 6,
    '{"error": {"code": 400, "message": "Invalid field"}}': 6, '{"error": {"code": 404}}': 6,
    '{"error": {"code": 500}}': 5, '{"error": {"code": 504}}': 5,
}


class ChangedReplyLabelTests(unittest.TestCase):
    def test_exit_code_for_each_raw_reply(self):
        jobs = [
            (skill, argv, kind, expected)
            for skill, (argv, arcgis) in SKILLS.items()
            for kind, expected in {**CASES, **(ARCGIS_CASES if arcgis else {})}.items()
        ]

        def run(job):
            skill, argv, kind, _expected = job
            cli = ROOT / "skills" / skill / "scripts" / "cli.py"
            with tempfile.TemporaryDirectory() as home:
                return subprocess.run(
                    [sys.executable, "-c", RUN, kind, str(cli), *argv, "--json"], capture_output=True, text=True, timeout=60, check=False,
                    env={"PATH": "/usr/bin:/bin", "HOME": home, "XDG_CACHE_HOME": home, "PROXY_RETRIES": "1", "PYTHONDONTWRITEBYTECODE": "1"},
                )

        with ThreadPoolExecutor(8) as pool:
            for (skill, _argv, kind, expected), done in zip(jobs, pool.map(run, jobs)):
                with self.subTest(skill=skill, reply=kind):
                    self.assertEqual(done.returncode, expected, (done.stdout + done.stderr)[-600:])

    def test_a_smoke_probe_with_several_sources_fails_if_one_has_changed(self):
        """One changed source of several leaves the answer partial, with exit 0. That is a failure, not a pass or a skip."""
        camping = lambda code: {"results": [{"council": "Christchurch City"}, {"error": {"code": code, "message": "x"}}]}  # noqa: E731
        place = lambda code: {"match_status": "one_match", "total_matches": 21, "results": [{  # noqa: E731
            "lat": -36.8716, "areas_status": "partial", "name": "Wellington City", "boundary_sets": [
                {"boundary_set": "a", "status": "unavailable", "error": "x", "error_code": code, "areas": []}]}]}
        for skill, reply, probes in (("nz-camping-dog-rules", camping, slice(0, 1)), ("nz-place", place, None)):
            folder = ROOT / "skills" / skill / "scripts"
            for code, expected in ((6, 1), (5, 0), (4, 0)):
                with self.subTest(skill=skill, code=code), mock.patch.object(sys, "path", [str(folder), str(ROOT / "lib"), *sys.path]):
                    spec = importlib.util.spec_from_file_location(f"smoke_{skill.replace('-', '_')}", folder / "smoke_test.py")
                    smoke = importlib.util.module_from_spec(spec)
                    fixtures = mock.MagicMock(run=lambda: 0)
                    done = subprocess.CompletedProcess([], 0, stdout=json.dumps(reply(code)), stderr="")
                    out = io.StringIO()
                    with mock.patch.dict(sys.modules, {"test_offline": fixtures}), contextlib.redirect_stdout(out):
                        spec.loader.exec_module(smoke)
                        if probes:
                            smoke.PROBES = smoke.PROBES[probes]
                        with mock.patch.object(smoke.subprocess, "run", return_value=done):
                            self.assertEqual(smoke.main(), expected, out.getvalue())
                    self.assertFalse(skill == "nz-camping-dog-rules" and "[PASS] live" in out.getvalue(), out.getvalue())


if __name__ == "__main__":
    unittest.main()
