"""An empty value, usually a variable that was not set, must not widen a question to everything."""
import argparse
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
import cli_args  # noqa: E402

COMMANDS = (
    ("class4-grants-nz", ["grants", "--recipient", ""]),
    ("gns-hazards-nz", ["landslide-probability", "--event", "", "--json"]),
    ("gns-hazards-nz", ["landslide-probability", "--event=", "--json"]),
    ("grocer-nz", ["stores", "--vendor", ""]),
    ("medsafe-medicines-nz", ["search", ""]),
    ("nz-climate-history", ["stations", "--search", " "]),
    ("nz-fire-season", ["zones", "--region", ""]),
    ("nz-stac", ["collections", "--kind", "imagery", "--region", ""]),
    ("nz-grants", ["class4", "--funder", ""]),
)


class CliArgsTests(unittest.TestCase):
    def test_empty_values_are_refused(self):
        class Refused(Exception):
            pass

        class Parser(argparse.ArgumentParser):
            def error(self, message):
                raise Refused(message)

        parser = Parser()
        parser.add_argument("--event")
        parser.add_argument("name", nargs="?")
        for argv, words in ((["--event", ""], "--event was"), (["--event", "  "], "--event was"), (["--event="], "--event was"), ([""], "an argument was")):
            with self.subTest(argv), self.assertRaisesRegex(Refused, words):
                cli_args.parse(parser, argv)
        for argv in ([], ["--event", "a"], ["--event=a b", "x"], ["a=", "--event", "b="]):
            cli_args.parse(parser, argv)

    def test_skills_refuse_them_before_asking_a_source(self):
        def run(case):
            skill, argv = case
            return case, subprocess.run([sys.executable, str(ROOT / "skills" / skill / "scripts" / "cli.py"), *argv], capture_output=True, text=True, timeout=30, check=False)

        with ThreadPoolExecutor(4) as pool:
            for case, done in pool.map(run, COMMANDS):
                with self.subTest(case):
                    self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                    self.assertIn("empty value", done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
