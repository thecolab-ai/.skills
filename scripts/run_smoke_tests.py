#!/usr/bin/env python3
"""Run smoke tests with one machine-readable result contract."""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "lib"))

from skill_metadata import iter_skill_dirs, load_skill  # noqa: E402

# Redact while the smoke job still has the credential values, before artifacts.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from smoke_failure_issues import redact_log  # noqa: E402


PASS_LINE = re.compile(r"^\s*(?:\[PASS\]|PASS\b|OK\b|✓)", re.I)
FAIL_LINE = re.compile(r"^\s*(?:\[FAIL\]|FAIL\b|✗)", re.I)
FAILURE_KIND = re.compile(
    r"^\s*(?:\[FAIL\]|FAIL\b|✗)\s*(fixture|contract|live|schema|parser)\b",
    re.I,
)
ASSERTION_KIND = re.compile(
    r"^\s*(?:\[PASS\]|PASS\b|OK\b|✓)\s*(fixture|contract|live)\b",
    re.I,
)
SKIP_LINE = re.compile(r"^\s*(?:\[SKIP\]|SKIP\b)", re.I)
GENERIC_LIVE_SUMMARY = re.compile(
    r"\blive\s+(?:smoke\s+)?(?:assertions?|checks?)\s+(?:completed|passed)\b",
    re.I,
)
CREDENTIAL_MARKER = re.compile(
    r"requires?.*(?:api[_ ]?key|token|credential|username|password)|"
    r"[A-Z][A-Z0-9_]+_(?:API_?KEY|TOKEN|USERNAME|PASSWORD|CREDENTIALS?)",
    re.I,
)
NETWORK_MARKER = re.compile(
    r"network error|upstream unavailable|blocked after|nodename nor servname|"
    r"name or service not known|"
    r"temporary failure|timed? out|http (?:403|406|429|451|5\d\d)",
    re.I,
)
# A browser skill that could not start CloakBrowser for any reason other than the
# exit-76 session limit is broken, not an outage: never gate it on network words.
TRACEBACK_MARKER = re.compile(r"traceback|syntaxerror|browser_launch_failed", re.I)

# Evidence that the skill or its source has changed, so no other network would help.
BROKEN_MARKER = re.compile(
    r"\bhttp(?:\s+error)?\s*(?:404|410)\b|\bdead_link\b|declared allowlist|"
    r"schema_failure|schema_changed|source schema|unexpected\b.*\bschema\b|"
    r"missing (?:required|amount) column|\bexit(?: code| status)? 6\b|\"code\":\s*6\b|"
    r"\bschema error\b",
    re.I,
)
# A redirect to one of these fails the allowlist check, but it is a bot block.
CHALLENGE_MARKER = re.compile(
    r"bot[- ]?challenge|perfdrive\.com|captcha-delivery\.com|challenges\.cloudflare\.com",
    re.I,
)
# Words that show a failed check met a block, beyond NETWORK_MARKER's. Narrower
# than the "blocked" skip cause: a bare "blocked" can describe an expected result.
BLOCK_CONTEXT_MARKER = re.compile(
    CHALLENGE_MARKER.pattern + r"|bot_protection|rate[- _]?limited|\"error\":\s*\"blocked\"|"
    r"\bexit(?: code| status)? 4\b", re.I)
# Why a check was skipped, tested in this order after BROKEN_MARKER.
SKIP_CAUSES = (
    ("credential", re.compile(CREDENTIAL_MARKER.pattern + r"|credential|authentication required", re.I)),
    ("blocked", re.compile(
        CHALLENGE_MARKER.pattern + r"|\bblocked\b|bot_protection|rate[- _]?limited|"
        r"\bhttp\s*(?:403|406|429|451)\b|\bexit(?: code| status)? 4\b", re.I)),
    ("unavailable", re.compile(
        NETWORK_MARKER.pattern + r"|unavailable|timeout|\bexit(?: code)? 5\b", re.I)),
)
# An unlabelled line that reports a fault rather than progress.
ERROR_LINE = re.compile(
    r"\berrors?\b|exception\b|\bassert|\bmissing\b|\bmismatch|\binvalid\b|\bunexpected\b|\bunrecognised\b", re.I)
JSON_KEY = re.compile(r'"\w+"\s*:')
CHILD_EXIT = re.compile(r"\breturned non-zero exit status \d+", re.I)
OUTAGE_ONLY_WORDS = re.compile(r"\breturned non-zero exit status [45]\b|\bunreachable\b", re.I)
SCHEMA_EXIT_CODE = 6
BLOCKED_EXIT_CODE = 4


def broken_evidence(text: str) -> str:
    """Return the first line showing a fault that is not a network block, or ''."""
    return next(
        (
            line.strip()
            for line in text.splitlines()
            if BROKEN_MARKER.search(line) and not CHALLENGE_MARKER.search(line)
        ),
        "",
    )


def skip_cause(block: str) -> str:
    """Name why a check was skipped; `other` covers deliberate and unexplained skips."""
    if broken_evidence(block):
        return "broken"
    return next((name for name, marker in SKIP_CAUSES if marker.search(block)), "other")


def result_blocks(streams: tuple[str, ...]) -> list[tuple[str, str]]:
    """Group each status line with the detail lines printed under it.

    Streams stay separate: stderr often holds messages from deliberate fixture
    failures, which must not be read as the detail of the last skip on stdout.
    """
    blocks: list[tuple[str, str]] = []
    for stream in streams:
        kind, lines = "none", []
        for line in stream.splitlines():
            found = next(
                (name for name, marker in (("fail", FAIL_LINE), ("skip", SKIP_LINE), ("pass", PASS_LINE))
                 if marker.search(line)),
                None,
            )
            if found:
                blocks.append((kind, "\n".join(lines)))
                kind, lines = found, []
            lines.append(line)
        blocks.append((kind, "\n".join(lines)))
    return [(kind, text) for kind, text in blocks if text.strip()]


def shows_outage(line: str) -> bool:
    return bool(
        NETWORK_MARKER.search(line) or BLOCK_CONTEXT_MARKER.search(line) or OUTAGE_ONLY_WORDS.search(line)
    )


def reports_unexplained_error(line: str) -> bool:
    """Whether an unlabelled line names an error without saying it was an outage."""
    return (
        bool(ERROR_LINE.search(JSON_KEY.sub("", line)))
        and skip_cause(line) not in {"blocked", "unavailable"}
        and not TRACEBACK_MARKER.search(line)  # already a failure in its own right
    )


def unexplained_failures(streams: tuple[str, ...], exit_code: int, timed_out: bool) -> tuple[list[str], bool]:
    """Return the failures no outage accounts for, and whether any outage was seen.

    Each failure needs its own evidence, on its line or in the unlabelled lines
    beside it. Smokes print those lines either all above or all below their
    [FAIL], so one layout must fit a whole stream: evidence is never shared, and
    one blocked probe cannot excuse another check. Evidence that names no check
    (exit code 4, or a line on the other stream) counts only when nothing else
    could account for it.
    """
    failed: list[str] = []
    errors: list[str] = []
    unlabelled: list[str] = []
    explained = claimed = False
    loose = 0
    for stream in streams:
        above = False
        no_evidence_above: list[str] = []
        no_evidence_below: list[str] = []
        failures = 0
        for kind, text in result_blocks((stream,)):
            lines = text.splitlines()
            head, detail = ("", lines) if kind == "none" else (lines[0].strip(), lines[1:])
            outages = sum(shows_outage(line) for line in detail)
            if exit_code != 0:
                errors.extend(line.strip() for line in detail if reports_unexplained_error(line))
            if kind == "skip":
                claimed = claimed or skip_cause(text) in {"blocked", "unavailable"}
                above = False
                continue
            if kind == "fail":
                failures += 1
                if not shows_outage(head):
                    if not above:
                        no_evidence_above.append(head)
                    if not outages:
                        no_evidence_below.append(head)
            else:
                loose += outages
                unlabelled.extend(line.strip() for line in detail if line.strip() and not shows_outage(line))
            # Detail below a failure that already named its outage may repeat it, so
            # it never excuses the next failure.
            above = bool(outages) and not (kind == "fail" and shows_outage(head))
        stream_failed = min(no_evidence_below, no_evidence_above, key=len)
        explained = explained or failures > len(stream_failed)
        failed.extend(stream_failed)
    outage_seen = bool(explained or loose or exit_code == BLOCKED_EXIT_CODE)
    if not (explained or claimed):
        if len(failed) == 1 and not errors and outage_seen:
            return [], True
        if len(errors) == 1 and not failed and not loose and exit_code == BLOCKED_EXIT_CODE:
            return [], True
        # A smoke that lets its child commands write to stderr prints one error each.
        if failed and not errors and loose >= len(failed) and all(CHILD_EXIT.search(line) for line in failed):
            return [], True
    if claimed and exit_code != 0 and not (timed_out or failed or errors or explained or loose):
        # A skipped check does not end a run, so something else these lines describe did.
        return unlabelled, outage_seen
    return failed + errors, outage_seen


def assertion_kind(line: str) -> str | None:
    match = ASSERTION_KIND.search(line)
    return match.group(1).lower() if match else None


def failure_kind(line: str) -> str | None:
    match = FAILURE_KIND.search(line)
    return match.group(1).lower() if match else None


def changed_skills(base: str) -> list[str]:
    completed = subprocess.run(
        ["git", "diff", "--name-only", f"{base}...HEAD"],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or f"could not diff from {base}")
    names = {
        parts[1]
        for line in completed.stdout.splitlines()
        if (parts := Path(line).parts) and len(parts) >= 3 and parts[0] == "skills"
    }
    return sorted(names)


def static_assertions(path: Path) -> int:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError):
        return 0
    count = sum(isinstance(node, ast.Assert) for node in ast.walk(tree))
    count += sum(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"check", "require", "assert_true", "assert_equal"}
        for node in ast.walk(tree)
    )
    return count


# CloakBrowser 0.7+ claims a free licence key when none is configured, and a
# free key allows one concurrent browser session. Parallel browser smokes then
# fail with CloakBrowserLicenseError (session limit), so they share one lane.
BROWSER_LANE = threading.Lock()


def uses_browser(skill_dir: Path) -> bool:
    """Return whether a skill's scripts can launch CloakBrowser."""
    for script in sorted((skill_dir / "scripts").glob("*.py")):
        try:
            if "cloakbrowser" in script.read_text(encoding="utf-8").lower():
                return True
        except (OSError, UnicodeDecodeError):
            continue
    return False


def run_in_lane(skill_dir: Path, timeout: int) -> dict[str, object]:
    """Run one smoke, serialising CloakBrowser skills when the browser is enabled."""
    if os.environ.get("COLAB_SMOKE_WITH_CLOAKBROWSER") == "1" and uses_browser(skill_dir):
        with BROWSER_LANE:
            return run_one(skill_dir, timeout)
    return run_one(skill_dir, timeout)


# Shopify counts requests from one address across all its stores, so probing many at once
# limits them all. They share one spaced lane, and any still limited get a later second try.
SHARED_STORE = re.compile(r"/products\.json|/search/suggest\.json|shopify", re.I)
STORE_GAP = 5
RATE_LIMIT_PAUSE = 120


def uses_shared_store(skill_dir: Path) -> bool:
    try:
        return bool(SHARED_STORE.search((skill_dir / "scripts" / "cli.py").read_text(encoding="utf-8")))
    except (OSError, UnicodeDecodeError):
        return False


def smoke_groups(skill_dirs: list[Path]) -> list[list[Path]]:
    """Skills that may run at the same time, apart from the stores, which run in turn."""
    stores = [path for path in skill_dirs if uses_shared_store(path)]
    return [group for group in (stores, *([path] for path in skill_dirs if path not in stores)) if group]


def run_group(skill_dirs: list[Path], timeout: int, gap: float = STORE_GAP) -> list[dict[str, object]]:
    results = []
    for position, path in enumerate(skill_dirs):
        if position:
            time.sleep(gap)
        results.append(run_in_lane(path, timeout))
    return results


def was_rate_limited(result: dict[str, object]) -> bool:
    """Whether a source asked this smoke to slow down before any live assertion."""
    return (result["status"] == "gated" and not result.get("live_assertions")
            and "rate-limited" in str(result.get("log")))


def retry_rate_limited(
    results: list[dict[str, object]], timeout: int, pause: float = RATE_LIMIT_PAUSE
) -> list[dict[str, object]]:
    """Probe each rate-limited skill once more, one at a time. The second outcome stands."""
    limited = [result for result in results if was_rate_limited(result)]
    if not limited:
        return results
    time.sleep(pause)
    again = run_group([REPO_ROOT / "skills" / str(result["skill"]) for result in limited], timeout)
    return [result for result in results if result not in limited] + again


def smoke_command(path: Path) -> list[str]:
    requirements = path.parents[1] / "requirements.txt"
    use_cloakbrowser = os.environ.get("COLAB_SMOKE_WITH_CLOAKBROWSER") == "1"
    if shutil.which("uv") and (requirements.is_file() or use_cloakbrowser):
        command = ["uv", "run", "--no-project"]
        if requirements.is_file():
            command.extend(("--with-requirements", str(requirements)))
        if use_cloakbrowser:
            command.extend(("--with", "cloakbrowser"))
        command.extend(("python", str(path)))
        return command
    return [sys.executable, str(path)]


def run_one(skill_dir: Path, timeout: int) -> dict[str, object]:
    smoke = skill_dir / "scripts" / "smoke_test.py"
    metadata = load_skill(skill_dir).metadata
    if not smoke.is_file():
        return {
            "schema_version": "1",
            "skill": skill_dir.name,
            "status": "fail",
            "fixture_assertions": 0,
            "contract_assertions": 0,
            "live_assertions": 0,
            "static_assertion_sites": 0,
            "skips": [],
            "skip_causes": [],
            "source_health": "untested",
            "declared_source_health": metadata.get("thecolab.health", "untested"),
            "raw_exit_code": 1,
            "log": "missing scripts/smoke_test.py",
        }
    try:
        environment = os.environ.copy()
        environment.setdefault(
            "UV_CACHE_DIR", str(Path(tempfile.gettempdir()) / "thecolab-uv-cache")
        )
        # Otherwise output the smoke has not flushed is lost if it is stopped.
        environment["PYTHONUNBUFFERED"] = "1"
        completed = subprocess.run(
            smoke_command(smoke),
            cwd=REPO_ROOT,
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
            env=environment,
        )
        streams = (completed.stdout.strip(), completed.stderr.strip())
        exit_code = completed.returncode
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        # Keep what the smoke printed before it was stopped: a failure it already
        # reported is still a failure. The partial output is bytes even in text mode.
        streams = tuple(
            (part.decode("utf-8", "replace") if isinstance(part, bytes) else part or "").strip()
            for part in (exc.stdout, exc.stderr)
        ) + (f"smoke timeout after {timeout}s: {exc}",)
        exit_code = 5
        timed_out = True

    streams = tuple(redact_log(stream) for stream in streams)
    log = "\n".join(stream for stream in streams if stream)
    lines = log.splitlines()
    blocks = result_blocks(streams)
    skip_blocks = [text for kind, text in blocks if kind == "skip"]
    skips = [block.splitlines()[0].strip() for block in skip_blocks]
    skip_causes = [skip_cause(block) for block in skip_blocks]
    pass_candidates = [
        (index, line)
        for index, line in enumerate(lines)
        if PASS_LINE.search(line)
        and "--help" not in line
        and "skips without" not in line
    ]
    # Legacy test wrappers sometimes print [PASS] after the test body already
    # emitted [SKIP]. Do not turn that wrapper bookkeeping into an assertion.
    passes = [
        line
        for index, line in pass_candidates
        if index == 0
        or not SKIP_LINE.search(lines[index - 1])
        or assertion_kind(line) in {"fixture", "contract"}
        if not (skips and GENERIC_LIVE_SUMMARY.search(line))
    ]
    classified = [(kind, line) for line in passes if (kind := assertion_kind(line))]
    fixture_passes = [line for kind, line in classified if kind == "fixture"]
    live_passes = [line for kind, line in classified if kind == "live"]
    contract_passes = [line for kind, line in classified if kind == "contract"]
    classified_passes = fixture_passes + live_passes + contract_passes
    static_count = static_assertions(smoke)

    explicit_failure_lines = [line for line in lines if FAIL_LINE.search(line)]
    # The runner's own timeout explains a run that reported no failure, nothing more.
    unexplained, outage_seen = unexplained_failures(streams[:2], exit_code, timed_out)
    broken = [
        evidence
        for kind, text in blocks
        if kind in {"skip", "fail"} and (evidence := broken_evidence(text))
    ]
    # The last line of a failed run is normally the error it stopped on.
    last_line = lines[-1] if exit_code != 0 and lines else ""
    if result_blocks((last_line,)) == [("none", last_line)] and broken_evidence(last_line):
        broken.append(last_line.strip())
    elif exit_code == SCHEMA_EXIT_CODE:
        broken.append(f"exit code {SCHEMA_EXIT_CODE} is a source schema or parser failure")
    deterministic_failure = bool(broken or unexplained) or bool(TRACEBACK_MARKER.search(log)) or any(
        (kind := failure_kind(line)) in {"fixture", "schema", "parser", "contract"}
        or (kind is None and exit_code == 0)
        for line in explicit_failure_lines
    )
    # A reported failure is never a pass, even when the smoke exits 0.
    outage_only = (
        not deterministic_failure
        and (exit_code != 0 or bool(explicit_failure_lines))
        and (outage_seen or timed_out)
    )
    if deterministic_failure:
        status = "fail"
        # Say so in the log, which is what the nightly issue shows.
        log += "".join(f"\nerror: broken, not blocked: {reason}" for reason in broken)
        log += "".join(
            f"\nerror: no outage explains: {reason}" for reason in unexplained if reason not in broken
        )
    elif outage_only:
        status = "gated"
        skips.append("upstream outage prevented live assertions")
        blocked = any(skip_cause(text) == "blocked" for kind, text in blocks if kind == "fail")
        blocked = blocked or skip_cause(last_line) == "blocked" or exit_code == BLOCKED_EXIT_CODE
        skip_causes.append("blocked" if blocked else "unavailable")
    elif exit_code != 0:
        status = "fail"
    elif not live_passes and skips:
        status = "gated"
    elif classified_passes:
        status = "pass"
    else:
        status = "untested"

    if outage_only or status == "fail":
        observed_health = "degraded"
    elif status == "gated":
        observed_health = "gated"
    elif live_passes:
        observed_health = "healthy"
    else:
        observed_health = "untested"

    return {
        "schema_version": "1",
        "skill": skill_dir.name,
        "status": status,
        "fixture_assertions": len(fixture_passes),
        "contract_assertions": len(contract_passes),
        "live_assertions": len(live_passes),
        "static_assertion_sites": static_count,
        "skips": skips,
        "skip_causes": skip_causes,
        "source_health": observed_health,
        "declared_source_health": metadata.get("thecolab.health", "untested"),
        "raw_exit_code": exit_code,
        "log": log,
    }


def write_summary(results: list[dict[str, object]]) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return
    counts = {
        state: sum(result["status"] == state for result in results)
        for state in ("pass", "gated", "untested", "fail")
    }
    lines = [
        "## Skill smoke results",
        "",
        "| Skill | Status | Fixtures | Contract | Live | Skips | Why skipped |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    lines.extend(
        "| "
        f"`{result['skill']}` | {result['status']} | "
        f"{result['fixture_assertions']} | {result['contract_assertions']} | "
        f"{result['live_assertions']} | {len(result['skips'])} | "
        f"{', '.join(sorted(set(result['skip_causes'])))} |"
        for result in results
    )
    lines.extend(
        (
            "",
            f"PASS: {counts['pass']} | GATED: {counts['gated']} | "
            f"UNTESTED: {counts['untested']} | FAIL: {counts['fail']}",
            "",
        )
    )
    for result in results:
        if result["status"] == "fail":
            lines.extend(
                (
                    f"<details><summary>{result['skill']}</summary>",
                    "",
                    "```",
                    str(result["log"]),
                    "```",
                    "</details>",
                    "",
                )
            )
    with Path(summary_path).open("a", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "skills", nargs="*", help="optional skill names; defaults to all"
    )
    parser.add_argument(
        "--changed-from", help="run skills changed from this git revision"
    )
    parser.add_argument("--jobs", type=int, default=16)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--summary-json",
        action="store_true",
        help="emit counts plus failing, untested, and missing-fixture records",
    )
    args = parser.parse_args()
    try:
        names = args.skills or (
            changed_skills(args.changed_from) if args.changed_from else []
        )
    except RuntimeError as exc:
        parser.error(str(exc))
    if names:
        skill_dirs = [REPO_ROOT / "skills" / name for name in names]
    elif args.changed_from:
        skill_dirs = []
    else:
        skill_dirs = list(iter_skill_dirs(REPO_ROOT))
    with ThreadPoolExecutor(
        max_workers=min(max(1, args.jobs), max(1, len(skill_dirs)))
    ) as executor:
        groups = executor.map(lambda group: run_group(group, args.timeout), smoke_groups(skill_dirs))
        results = [result for group in groups for result in group]
    results = retry_rate_limited(results, args.timeout)
    results.sort(key=lambda result: str(result["skill"]))
    write_summary(results)
    if args.summary_json:
        counts = {
            state: sum(result["status"] == state for result in results)
            for state in ("pass", "gated", "untested", "fail")
        }
        print(
            json.dumps(
                {
                    "schema_version": "1",
                    "counts": counts,
                    "results": results,
                    "failures": [
                        result for result in results if result["status"] == "fail"
                    ],
                    "untested": [
                        {"skill": result["skill"], "skips": result["skips"]}
                        for result in results
                        if result["status"] == "untested"
                    ],
                    "without_fixture_assertions": [
                        result["skill"]
                        for result in results
                        if result["fixture_assertions"] == 0
                    ],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    elif args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        for result in results:
            print(
                f"[{str(result['status']).upper()}] {result['skill']} "
                f"fixtures={result['fixture_assertions']} "
                f"contract={result['contract_assertions']} "
                f"live={result['live_assertions']} skips={len(result['skips'])}"
                + (f" why={','.join(sorted(set(result['skip_causes'])))}" if result["skips"] else "")
            )
            if result["status"] == "fail":
                print(result["log"])
        counts = {
            state: sum(result["status"] == state for result in results)
            for state in ("pass", "gated", "untested", "fail")
        }
        print(
            f"PASS: {counts['pass']}, GATED: {counts['gated']}, "
            f"UNTESTED: {counts['untested']}, FAIL: {counts['fail']}"
        )
    return 1 if any(result["status"] == "fail" for result in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
