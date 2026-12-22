"""A source that is down can say how long to wait. No skill may drop that, in either output form."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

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
    "nz-stac": ("point", *POINT, "--collection", "elevation:new-zealand/new-zealand/dem_1m/2193"),
    "pharmac-schedule-nz": ("search", "olanzapine"),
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


def waits(value):
    """Every retry_after in a JSON answer, however deep."""
    if isinstance(value, dict):
        yield from (v for k, v in value.items() if k == "retry_after")
        value = list(value.values())
    for item in value if isinstance(value, list) else ():
        yield from waits(item)


class RetryTime(unittest.TestCase):
    def test_the_wait_is_shown_as_text_and_as_json(self):
        def ask(case):
            skill, status, extra = case
            with tempfile.TemporaryDirectory() as home:
                env = {k: v for k, v in os.environ.items() if k not in ("FETCH_PROXY", "HTTPS_PROXY", "https_proxy")}
                done = subprocess.run(
                    [sys.executable, "-c", RUN.replace("STATUS", str(status)), str(ROOT / "skills" / skill / "scripts/cli.py"), *COMMANDS[skill], *extra],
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


if __name__ == "__main__":
    unittest.main()
