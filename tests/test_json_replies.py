"""An empty or unreadable success from a JSON source is exit 6; only a real block is a block."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "tests" / "fixtures" / "fake_reply_cli.py"
sys.path[:0] = [str(ROOT / "lib"), str(ROOT / "skills" / "nz-species" / "scripts")]
import json_reply  # noqa: E402

HTML = "text/html; charset=utf-8"
UNREADABLE = {
    "empty, HTML type": ["", HTML, None, 200],
    "blank, JSON type": [" \n", "application/json", None, 200],
    "empty, no type": ["", "", None, 200],
    "empty, labelled gzip": ["", HTML, "gzip", 200],
    "maintenance page": ["<!doctype html><title>Maintenance</title><h1>We'll be back soon</h1>", HTML, None, 200],
    "page labelled JSON": ["<html><body>Service unavailable</body></html>", "application/json", None, 200],
    "plain words": ["Service temporarily unavailable", "text/plain", None, 200],
}
WALLS = {
    "HTTP 403": ["", HTML, None, 403],
    "HTTP 429": ["", HTML, None, 429],
    "Cloudflare": ["<title>Just a moment...</title>", HTML, None, 200],
    "Akamai": ["<TITLE>Access Denied</TITLE><H1>Access Denied</H1>You don't have permission to access this", HTML, None, 200],
    "F5": ["<html>The requested URL was rejected. Please consult with your administrator.</html>", HTML, None, 200],
}
COMMANDS = {
    "digitalnz-nz": [["search", "kiwi"], ["get", "123"]],
    "doc-nz": [["great-walks"], ["places"]],
    "lawa-nz": [["river-sites"]],
    "nz-electricity": [["outages"], ["outages", "--company", "unison"], ["spot"], ["carbon"]],
    "nz-libraries": [["search", "kiwi", "--network", "auckland"], ["search", "kiwi", "--network", "christchurch"]],
    "nz-species": [["status", "kea"], ["near", "--lat", "-42.94", "--lon", "171.56"]],
    "nz-utility-outages": [["outages", "--utility", name] for name in ("watercare", "wellington", "kiwirail", "electra", "networkwaitaki")],
    "the-warehouse-nz": [["stores"]],
    "biosecurity-nz": [["restrictions"], ["notifiable"]],
}


def run(skill, replies):
    env = {key: value for key, value in os.environ.items() if key.upper() not in ("FETCH_PROXY", "HTTPS_PROXY", "HTTP_PROXY")}
    done = subprocess.run(
        [sys.executable, str(RUNNER), str(ROOT / "skills" / skill / "scripts" / "cli.py")],
        input=json.dumps({"replies": replies, "argv": COMMANDS[skill]}), capture_output=True, text=True, timeout=180, env=env, check=False,
    )
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)


class JsonReplyTests(unittest.TestCase):
    def test_unreadable_success_is_never_a_block(self):
        for skill in COMMANDS:
            for argv, results in run(skill, UNREADABLE).items():
                for name, (code, output) in results.items():
                    with self.subTest(skill=skill, argv=argv, reply=name):
                        self.assertEqual(code, 6, output)
                        self.assertNotRegex(output.lower(), "blocked|copy taken")

    def test_real_blocks_stay_blocks(self):
        for skill in COMMANDS:
            # nz-electricity has always given exit 5 for HTTP 429, which it still names as a rate limit.
            walls = {name: reply for name, reply in WALLS.items() if (skill, name) != ("nz-electricity", "HTTP 429")}
            for argv, results in run(skill, walls).items():
                for name, (code, output) in results.items():
                    with self.subTest(skill=skill, argv=argv, reply=name):
                        # These two answer a block with exit 0 and a label: a dated copy, or status "blocked".
                        labelled = argv in ("status kea", "notifiable")
                        self.assertEqual(code, 0 if labelled else 4, output)
                        self.assertRegex(output.lower(), "block|rate.limited|daily limit")

    def test_species_copy_is_used_only_when_the_source_could_not_be_read(self):
        down = {"timeout": ["", "", None, None], "HTTP 503": ["", HTML, None, 503], **WALLS}
        for name, (code, output) in run("nz-species", down)["status kea"].items():
            with self.subTest(reply=name):
                record = json.loads(output)["results"][0]
                self.assertEqual((code, record["history"]), (0, None))
                self.assertTrue(record["checked"].startswith("copy taken"))
        odd = {"unknown encoding": ["x", "application/json", "br", 200], "null": ["null", HTML, None, 200], "no assessments": ["[]", HTML, None, 200]}
        for name, (code, output) in run("nz-species", odd)["status kea"].items():
            with self.subTest(reply=name):
                self.assertEqual((code, json.loads(output)["results"]), (6, []))

    def test_block_page_words_inside_real_data_are_data(self):
        reply = json.dumps({"search": {"result_count": 0, "results": [], "note": "Just a moment; access denied"}})
        for argv, results in run("digitalnz-nz", {"data": [reply, "application/json", None, 200]}).items():
            with self.subTest(argv=argv):
                self.assertNotRegex(results["data"][1].lower(), "challenge|blocked")

    def test_a_block_page_is_retried_and_the_next_answer_used(self):
        pages = [b"<html>The requested URL was rejected. Please consult with your administrator.</html>", b'{"ok": true}']

        def fetch_bytes(url, *, is_challenge, **_options):
            body = next(page for page in pages if not is_challenge(page.decode()))
            return body, "application/json", url

        with mock.patch.object(json_reply.nzfetch, "fetch_bytes", side_effect=fetch_bytes):
            self.assertEqual(json_reply.fetch_json("https://example.test/"), {"ok": True})

    def test_wall_words(self):
        for page in (
            "<h1>Sorry, you have been blocked</h1>",
            "<p>Please complete the CAPTCHA to continue</p>",
            "<p>Verify you&rsquo;re human</p>",
            "<title>Vercel Security Checkpoint</title>",
            "<h1>403 Forbidden</h1>",
            "<script src='https://geo.captcha-delivery.com/c.js'></script>",
            "Access to this page has been denied",
        ):
            self.assertTrue(json_reply.is_wall(page), page)
        for page in (
            "",
            "<h1>Down for maintenance</h1>",
            "Warning: Access denied for user 'www'@'localhost' (using password: YES)",
            "<noscript>You need to enable JavaScript to run this app.</noscript>",
            "<script src='/cdn-cgi/challenge-platform/scripts/jsd/main.js'></script><footer>This site is protected by reCAPTCHA</footer>",
            "<!-- access denied --><style>.access-denied{}</style><h1>500 Internal Server Error</h1>",
            "<h1>Sign in to continue</h1>",
        ):
            self.assertFalse(json_reply.is_wall(page), page)

    def test_every_copy_is_the_same(self):
        copies = list(ROOT.glob("skills/*/scripts/json_reply.py"))
        self.assertEqual({path.parents[1].name for path in copies}, set(COMMANDS))
        self.assertEqual(len({path.read_bytes() for path in copies}), 1)


if __name__ == "__main__":
    unittest.main()
