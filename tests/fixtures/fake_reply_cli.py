"""Run a skill's CLI with only the socket layer faked, so every reply passes through lib/nzfetch.

usage: fake_reply_cli.py CLI_PATH < {"replies": {name: [body, content_type, encoding, status]}, "argv": [[...], ...]}
Prints {"argv joined by spaces": {name: [exit_code, output]}}.
"""
import contextlib
import email.message
import importlib.util
import io
import json
import pathlib
import sys
import urllib.error
import urllib.request

CLI = pathlib.Path(sys.argv[1]).resolve()


class Reply(io.BytesIO):
    status = code = 200

    def __init__(self, url, body, headers):
        super().__init__(body)
        self.url, self.headers = url, headers

    def geturl(self):
        return self.url


def fake_open(reply):
    body, content_type, encoding, status = reply

    def opened(_self, request, data=None, timeout=None):
        url = request if isinstance(request, str) else request.full_url
        if status is None:
            raise TimeoutError("timed out")
        headers = email.message.Message()
        if content_type:
            headers["Content-Type"] = content_type
        if encoding:
            headers["Content-Encoding"] = encoding
        if status != 200:
            raise urllib.error.HTTPError(url, status, "fixture", headers, io.BytesIO(body.encode()))
        return Reply(url, body.encode(), headers)

    return opened


def main():
    asked = json.load(sys.stdin)
    sys.path[:0] = [str(CLI.parent), str(CLI.parents[3] / "lib")]
    spec = importlib.util.spec_from_file_location("skill_cli", CLI)
    cli = importlib.util.module_from_spec(spec)
    sys.modules["skill_cli"] = cli
    spec.loader.exec_module(cli)
    found = {}
    for argv in asked["argv"]:
        results = found[" ".join(argv)] = {}
        for name, reply in asked["replies"].items():
            urllib.request.OpenerDirector.open = fake_open(reply)
            sys.argv = [str(CLI), *argv, "--json"]
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                try:
                    code = cli.main()
                except SystemExit as exc:
                    code = exc.code
            results[name] = [code or 0, out.getvalue()]
    print(json.dumps(found))


if __name__ == "__main__":
    main()
