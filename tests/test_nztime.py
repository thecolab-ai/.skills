import os
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
import nztime  # noqa: E402

# Python without a time zone database, as on Windows. A database added as the tzdata package is hidden too.
NO_ZONES = "import sys; sys.modules['tzdata'] = None; import runpy; sys.argv = sys.argv[1:]; import os; sys.path.insert(0, os.path.dirname(sys.argv[0])); runpy.run_path(sys.argv[0], run_name='__main__')"


class NewZealandTimeTests(unittest.TestCase):
    def test_the_rules_match_the_database(self):
        real, rules = ZoneInfo("Pacific/Auckland"), nztime.NewZealandTime()
        moment, stop = datetime(1991, 1, 1, tzinfo=timezone.utc), datetime(2038, 1, 1, tzinfo=timezone.utc)
        while moment < stop:
            a, b = moment.astimezone(real), moment.astimezone(rules)
            self.assertEqual((a.replace(tzinfo=None), a.fold, a.utcoffset(), a.dst(), a.tzname()), (b.replace(tzinfo=None), b.fold, b.utcoffset(), b.dst(), b.tzname()), moment)
            self.assertEqual(b.timestamp(), moment.timestamp())
            moment += timedelta(hours=1)

    def test_clock_times_that_repeat_or_do_not_exist(self):
        real, rules = ZoneInfo("Pacific/Auckland"), nztime.NewZealandTime()
        for year in (1995, 2006, 2007, 2008, 2026):
            for hours in range(0, 366 * 24):
                wall = datetime(year, 1, 1) + timedelta(hours=hours, minutes=30)
                for fold in (0, 1):
                    self.assertEqual(wall.replace(tzinfo=real, fold=fold).utcoffset(), wall.replace(tzinfo=rules, fold=fold).utcoffset(), (wall, fold))

    def test_skills_start_without_a_time_zone_database(self):
        """Regression: these stopped with ZoneInfoNotFoundError before they could print their help."""
        env = {**os.environ, "PYTHONTZPATH": ""}
        for skill in ("biosecurity-nz", "doc-nz", "mbie-fuel-prices-nz", "nz-electricity", "nz-libraries", "nz-utility-outages"):
            script = ROOT / "skills" / skill / "scripts" / "cli.py"
            done = subprocess.run([sys.executable, "-c", NO_ZONES, str(script), "--help"], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, (skill, done.stderr[-500:]))
            for path in sorted(script.parent.glob("*.py")):
                if not path.name.startswith("test_") and "checks" not in path.name:
                    self.assertNotIn("ZoneInfo(", path.read_text(encoding="utf-8"), f"{path} should use nztime.NZ")


if __name__ == "__main__":
    unittest.main()
