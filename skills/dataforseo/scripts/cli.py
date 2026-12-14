#!/usr/bin/env python3
"""DataForSEO CLI.

Read-only stdlib wrapper around DataForSEO v3 — SERP rank checks, keyword
research + discovery, competitor/domain analytics, backlinks, and App Store /
Play data — through a CLI that is easy for agents to script and humans to scan.
Most commands hit synchronous `live` endpoints; the App Store `appsearch` and
`appreviews` commands use async task_post/task_get and poll for a few seconds.

Auth: HTTP Basic with DATAFORSEO_LOGIN + DATAFORSEO_PASSWORD (your API
credentials from the DataForSEO dashboard, NOT your website login). Credentials
are only read inside commands that hit the API, so `--help` works without them.

Cost: every API call spends DataForSEO credits. `--limit` caps result rows.
See references/endpoints.md for approximate per-call costs.
"""
from __future__ import annotations

import argparse
import base64
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

BASE_URL = "https://api.dataforseo.com"
USER_AGENT = "thecolab-skills-dataforseo/1.0"
DEFAULT_TIMEOUT = 60  # Labs/backlinks live calls can be slow
API_HOST = "api.dataforseo.com"
EXIT_SCHEMA_FAILURE = 6

# Friendly location aliases -> DataForSEO location_code.
# Full list: https://api.dataforseo.com/v3/serp/google/locations
LOCATIONS = {
    "nz": 2554,
    "us": 2840,
    "uk": 2826,
    "gb": 2826,
    "au": 2036,
    "ca": 2124,
    "ie": 2372,
    "za": 2710,
    "in": 2356,
}


def die(message, code=1):
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(code)


def env_required(name):
    value = os.environ.get(name)
    if not value:
        die(
            f"missing {name}; export DATAFORSEO_LOGIN and DATAFORSEO_PASSWORD "
            f"(your API credentials from https://app.dataforseo.com/api-access) "
            f"before running this authenticated CLI"
        )
    return value


def env_login(primary):
    """Resolve the API login, accepting DATAFORSEO_USERNAME as an alias so a
    single set of env vars powers both this skill and the DataForSEO MCP."""
    for name in (primary, "DATAFORSEO_USERNAME"):
        value = os.environ.get(name)
        if value:
            return value
    die(
        f"missing {primary} (or DATAFORSEO_USERNAME); export your API login and "
        f"DATAFORSEO_PASSWORD (from https://app.dataforseo.com/api-access) "
        f"before running this authenticated CLI"
    )


def dig(obj, path, default=None):
    """Safely walk a dotted path through nested dicts."""
    cur = obj
    for key in path.split("."):
        if isinstance(cur, dict) and key in cur:
            cur = cur[key]
        else:
            return default
    return cur


def _reject_non_finite(token):
    raise ValueError(f"non-finite JSON constant: {token}")


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _first_not_none(*values):
    for value in values:
        if value is not None:
            return value
    return None


def _fmt_val(value, default="-"):
    return default if value is None else value


def _ensure_finite(value, path):
    if isinstance(value, float) and not math.isfinite(value):
        die(f"unexpected response schema for {path}: non-finite number", code=EXIT_SCHEMA_FAILURE)
    elif isinstance(value, dict):
        for item in value.values():
            _ensure_finite(item, path)
    elif isinstance(value, list):
        for item in value:
            _ensure_finite(item, path)


def _expect_dict(value, label, path):
    if not isinstance(value, dict):
        die(
            f"unexpected response schema for {path}: expected object for {label}, got {type(value).__name__}",
            code=EXIT_SCHEMA_FAILURE,
        )
    return value


def _expect_dict_list(value, label, path):
    if value is None:
        return []
    if not isinstance(value, list):
        die(
            f"unexpected response schema for {path}: expected list for {label}, got {type(value).__name__}",
            code=EXIT_SCHEMA_FAILURE,
        )
    for idx, item in enumerate(value):
        if not isinstance(item, dict):
            die(
                f"unexpected response schema for {path}: expected object at {label}[{idx}], got {type(item).__name__}",
                code=EXIT_SCHEMA_FAILURE,
            )
    return value


def _result_items(result, path):
    if not result:
        return []
    first = _expect_dict(result[0], "result[0]", path)
    return _expect_dict_list(first.get("items"), "result[0].items", path)


def strip_www(domain):
    """Drop a leading 'www.' prefix. NOT str.lstrip, which strips a char set
    (e.g. 'wise.com'.lstrip('www.') -> 'ise.com')."""
    text = (domain or "").lower()
    return text[4:] if text.startswith("www.") else text


def resolve_location(value):
    text = str(value).strip().lower()
    if text.isdigit():
        return int(text)
    if text in LOCATIONS:
        return LOCATIONS[text]
    known = ", ".join(sorted(LOCATIONS))
    die(f"unknown --location '{value}'; use a numeric location_code or one of: {known}")


def validate_api_url(url):
    """Keep Basic credentials on the one declared DataForSEO API origin."""
    try:
        parsed = urllib.parse.urlsplit(url)
        port = parsed.port
    except ValueError as exc:
        raise ValueError("invalid DataForSEO API URL") from exc
    if (
        parsed.scheme != "https"
        or (parsed.hostname or "").lower().rstrip(".") != API_HOST
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
    ):
        raise ValueError("DataForSEO credentials may only be sent to the declared API host")


class ExactApiRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_api_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class DataForSEOClient:
    def __init__(self, login, password):
        token = base64.b64encode(f"{login}:{password}".encode("utf-8")).decode("ascii")
        self.auth_header = f"Basic {token}"
        self.opener = urllib.request.build_opener(ExactApiRedirectHandler())

    def _send(self, method, path, payload=None):
        """Core HTTP call. Returns the parsed JSON envelope (unvalidated)."""
        url = f"{BASE_URL}/{path.lstrip('/')}"
        validate_api_url(url)
        try:
            body = json.dumps(payload, allow_nan=False).encode("utf-8") if payload is not None else None
        except ValueError as exc:
            die(f"invalid request payload for {path}: {exc}")
        headers = {
            "Authorization": self.auth_header,
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        if body is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=DEFAULT_TIMEOUT) as resp:
                validate_api_url(resp.geturl())
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            if exc.code in (401, 403):
                die(
                    f"DataForSEO auth failed (HTTP {exc.code}). Check your API credentials "
                    f"(DATAFORSEO_USERNAME/LOGIN + DATAFORSEO_PASSWORD), not your website login."
                )
            die(f"DataForSEO HTTP {exc.code} for {path}: {detail}")
        except urllib.error.URLError as exc:
            die(f"DataForSEO request failed for {path}: {exc.reason}")
        try:
            return json.loads(raw, parse_constant=_reject_non_finite)
        except (json.JSONDecodeError, ValueError) as exc:
            die(f"DataForSEO returned non-JSON for {path}: {exc}", code=EXIT_SCHEMA_FAILURE)

    def post(self, path, payload):
        """POST a live endpoint; validate envelope + first task; return its result list."""
        return self._first_task_result(self._send("POST", path, payload), path)

    def post_raw(self, path, payload):
        """POST and return the raw envelope (used by task_post to read the task id)."""
        return self._send("POST", path, payload)

    def get(self, path):
        """GET a task_get endpoint; return the raw envelope."""
        return self._send("GET", path)

    def _first_task_result(self, data, path):
        """Validate envelope + first task, return that task's `result` list."""
        data = _expect_dict(data, "response", path)
        _ensure_finite(data, path)
        status = data.get("status_code")
        if status != 20000:
            die(f"DataForSEO error {status} for {path}: {data.get('status_message')}")
        tasks = _expect_dict_list(data.get("tasks"), "tasks", path)
        if not tasks:
            die(f"DataForSEO returned no tasks for {path}")
        task = tasks[0]
        tstatus = task.get("status_code")
        if tstatus != 20000:
            die(f"DataForSEO task error {tstatus} for {path}: {task.get('status_message')}")
        return _expect_dict_list(task.get("result"), "tasks[0].result", path)


# DataForSEO task-status codes that mean "still working, keep polling".
_TASK_PENDING = {20100, 40100, 40601, 40602}


def run_task(client, base, payload, timeout=180, interval=6):
    """Submit an async App Data task (task_post) and poll task_get until ready.

    `base` is the endpoint stem, e.g. 'v3/app_data/apple/app_searches'.
    Returns the first task's `result` list, or dies on error / timeout.
    """
    post_path = f"{base}/task_post"
    posted = _expect_dict(client.post_raw(post_path, payload), "response", post_path)
    _ensure_finite(posted, post_path)
    if posted.get("status_code") != 20000:
        die(f"DataForSEO error for {post_path}: {posted.get('status_message')}")
    tasks = _expect_dict_list(posted.get("tasks"), "tasks", post_path)
    if not tasks:
        die(f"DataForSEO returned no task for {post_path}")
    task = tasks[0]
    if task.get("status_code") not in (20000, 20100):
        die(f"DataForSEO task error {task.get('status_code')} for {post_path}: "
            f"{task.get('status_message')}")
    task_id = task.get("id")
    if not task_id:
        die(f"DataForSEO returned no task id for {post_path}")

    get_path = f"{base}/task_get/advanced/{task_id}"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        time.sleep(interval)
        got = _expect_dict(client.get(get_path), "response", get_path)
        _ensure_finite(got, get_path)
        if got.get("status_code") not in (None, 20000):
            die(f"DataForSEO error {got.get('status_code')} for {get_path}: {got.get('status_message')}")
        got_tasks = _expect_dict_list(got.get("tasks"), "tasks", get_path)
        if not got_tasks:
            die(f"unexpected response schema for {get_path}: missing tasks", code=EXIT_SCHEMA_FAILURE)
        t = got_tasks[0]
        code = t.get("status_code")
        # Task-level 20000 = task complete. Return its result even when empty —
        # a zero-match query (no ranking apps, no reviews) is a valid empty set,
        # not a reason to poll until timeout. Still-pending tasks report a
        # _TASK_PENDING code, never 20000, so this can't return early.
        if code == 20000:
            return _expect_dict_list(t.get("result"), "tasks[0].result", get_path)
        if code not in _TASK_PENDING:
            die(f"DataForSEO task {task_id} failed ({code}): {t.get('status_message')}")
    die(f"DataForSEO task {task_id} not ready after {timeout}s; try a higher --timeout")


def get_client(args):
    return DataForSEOClient(
        login=env_login(args.login_env),
        password=env_required(args.password_env),
    )


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

def emit(args, human_lines, json_payload):
    if getattr(args, "json", False):
        try:
            print(json.dumps(json_payload, indent=2, ensure_ascii=False, allow_nan=False))
        except ValueError as exc:
            die(f"unexpected response schema: cannot serialize JSON ({exc})", code=EXIT_SCHEMA_FAILURE)
    else:
        print("\n".join(human_lines) if human_lines else "(no results)")


def fmt_table(rows, headers):
    """Render a list of tuples as an aligned text table."""
    if not rows:
        return ["(no rows)"]
    cols = list(zip(*([headers] + [tuple(str(c) for c in r) for r in rows])))
    widths = [max(len(c) for c in col) for col in cols]
    out = []
    out.append("  ".join(h.ljust(w) for h, w in zip(headers, widths)))
    out.append("  ".join("-" * w for w in widths))
    for r in rows:
        out.append("  ".join(str(c).ljust(w) for c, w in zip(r, widths)))
    return out


def truncate(text, n):
    text = "" if text is None else str(text)
    return text if len(text) <= n else text[: n - 1] + "…"


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_serp(args):
    loc = resolve_location(args.location)
    depth = max(args.limit, 1)
    payload = [{
        "keyword": args.keyword,
        "location_code": loc,
        "language_code": args.language,
        "depth": depth,
    }]
    path = "v3/serp/google/organic/live/advanced"
    result = get_client(args).post(path, payload)
    items = _result_items(result, path)
    organic = [i for i in items if i.get("type") == "organic"]

    if args.domain:
        target = strip_www(args.domain)
        hit = None
        for i in organic:
            dom = strip_www(i.get("domain"))
            if dom == target or dom.endswith("." + target) or target.endswith("." + dom):
                hit = i
                break
        payload_out = {
            "keyword": args.keyword,
            "domain": args.domain,
            "found": hit is not None,
            "rank_absolute": hit.get("rank_absolute") if hit else None,
            "rank_group": hit.get("rank_group") if hit else None,
            "url": hit.get("url") if hit else None,
            "checked_depth": depth,
        }
        if hit:
            lines = [
                f"{args.domain} ranks #{hit.get('rank_absolute')} (group #{hit.get('rank_group')}) "
                f"for '{args.keyword}' [{args.location}]",
                f"  {hit.get('url')}",
            ]
        else:
            lines = [f"{args.domain} not found in top {depth} for '{args.keyword}' [{args.location}]"]
        emit(args, lines, payload_out)
        return

    rows = [
        (_fmt_val(i.get("rank_absolute")), truncate(i.get("domain"), 30), truncate(i.get("title"), 50))
        for i in organic[: args.limit]
    ]
    lines = [f"Top {len(rows)} organic results for '{args.keyword}' [{args.location}]:", ""]
    lines += fmt_table(rows, ["#", "domain", "title"])
    emit(args, lines, {"keyword": args.keyword, "items": organic[: args.limit]})


def cmd_volume(args):
    loc = resolve_location(args.location)
    payload = [{
        "keywords": args.keywords,
        "location_code": loc,
        "language_code": args.language,
    }]
    result = get_client(args).post("v3/keywords_data/google_ads/search_volume/live", payload)
    rows = [
        (
            truncate(i.get("keyword"), 40),
            i.get("search_volume") if i.get("search_volume") is not None else "-",
            f"{i.get('cpc'):.2f}" if _is_number(i.get("cpc")) else "-",
            i.get("competition") if i.get("competition") not in (None, "") else "-",
        )
        for i in result
    ]
    rows.sort(key=lambda r: (r[1] if _is_number(r[1]) else -1), reverse=True)
    lines = [f"Search volume [{args.location}]:", ""]
    lines += fmt_table(rows, ["keyword", "volume", "cpc", "competition"])
    emit(args, lines, {"items": result})


def cmd_suggestions(args):
    loc = resolve_location(args.location)
    payload = [{
        "keyword": args.seed,
        "location_code": loc,
        "language_code": args.language,
        "limit": args.limit,
    }]
    path = "v3/dataforseo_labs/google/keyword_suggestions/live"
    result = get_client(args).post(path, payload)
    items = _result_items(result, path)
    rows = []
    for i in items:
        # keyword_suggestions items are flat (keyword_info.*), unlike ranked_keywords
        # which nests under keyword_data.*; accept either for robustness.
        kw = i.get("keyword") or dig(i, "keyword_data.keyword")
        vol = _first_not_none(
            dig(i, "keyword_info.search_volume"),
            dig(i, "keyword_data.keyword_info.search_volume"),
        )
        cpc = _first_not_none(
            dig(i, "keyword_info.cpc"),
            dig(i, "keyword_data.keyword_info.cpc"),
        )
        rows.append((
            truncate(kw, 45),
            vol if vol is not None else "-",
            f"{cpc:.2f}" if _is_number(cpc) else "-",
        ))
    lines = [f"Keyword suggestions for '{args.seed}' [{args.location}]:", ""]
    lines += fmt_table(rows, ["keyword", "volume", "cpc"])
    emit(args, lines, {"seed": args.seed, "items": items})


def cmd_ranked(args):
    loc = resolve_location(args.location)
    payload = [{
        "target": args.domain,
        "location_code": loc,
        "language_code": args.language,
        "limit": args.limit,
    }]
    path = "v3/dataforseo_labs/google/ranked_keywords/live"
    result = get_client(args).post(path, payload)
    items = _result_items(result, path)
    rows = []
    for i in items:
        kw = dig(i, "keyword_data.keyword")
        vol = dig(i, "keyword_data.keyword_info.search_volume")
        rank = dig(i, "ranked_serp_element.serp_item.rank_absolute")
        url = dig(i, "ranked_serp_element.serp_item.url")
        rows.append((truncate(kw, 35), vol if vol is not None else "-", rank if rank is not None else "-", truncate(url, 40)))
    total = dig(result[0], "total_count") if result else None
    lines = [f"Keywords {args.domain} ranks for [{args.location}] (showing {len(rows)} of {total}):", ""]
    lines += fmt_table(rows, ["keyword", "volume", "rank", "url"])
    emit(args, lines, {"target": args.domain, "total_count": total, "items": items})


def cmd_competitors(args):
    loc = resolve_location(args.location)
    payload = [{
        "target": args.domain,
        "location_code": loc,
        "language_code": args.language,
        "limit": args.limit,
    }]
    path = "v3/dataforseo_labs/google/competitors_domain/live"
    result = get_client(args).post(path, payload)
    items = _result_items(result, path)
    rows = []
    for i in items:
        dom = i.get("domain")
        inter = i.get("intersections")
        count = _first_not_none(
            dig(i, "full_domain_metrics.organic.count"),
            dig(i, "metrics.organic.count"),
        )
        etv = _first_not_none(
            dig(i, "full_domain_metrics.organic.etv"),
            dig(i, "metrics.organic.etv"),
        )
        rows.append((
            truncate(dom, 35),
            inter if inter is not None else "-",
            count if count is not None else "-",
            f"{etv:.0f}" if _is_number(etv) else "-",
        ))
    lines = [f"Competitors of {args.domain} [{args.location}]:", "", "(intersections = shared ranking keywords, etv = est. traffic value)"]
    lines += fmt_table(rows, ["domain", "shared_kw", "organic_kw", "etv"])
    emit(args, lines, {"target": args.domain, "items": items})


def cmd_domain(args):
    loc = resolve_location(args.location)
    payload = [{
        "target": args.domain,
        "location_code": loc,
        "language_code": args.language,
    }]
    path = "v3/dataforseo_labs/google/domain_rank_overview/live"
    result = get_client(args).post(path, payload)
    items = _result_items(result, path)
    raw_metrics = items[0].get("metrics") if items else None
    metrics = {} if raw_metrics is None else _expect_dict(raw_metrics, "items[0].metrics", path)
    raw_organic = metrics.get("organic")
    organic = {} if raw_organic is None else _expect_dict(raw_organic, "metrics.organic", path)
    raw_paid = metrics.get("paid")
    paid = {} if raw_paid is None else _expect_dict(raw_paid, "metrics.paid", path)
    payload_out = {"target": args.domain, "metrics": metrics}
    lines = [
        f"Domain overview for {args.domain} [{args.location}]:",
        "",
        f"  Organic keywords : {_fmt_val(organic.get('count'))}",
        f"  Est. traffic (ETV): {_fmt_val(organic.get('etv'))}",
        f"  Pos 1            : {_fmt_val(organic.get('pos_1'))}",
        f"  Pos 2-3          : {_fmt_val(organic.get('pos_2_3'))}",
        f"  Pos 4-10         : {_fmt_val(organic.get('pos_4_10'))}",
        f"  Paid keywords    : {_fmt_val(paid.get('count'))}",
    ]
    emit(args, lines, payload_out)


def cmd_backlinks(args):
    payload = [{"target": args.domain}]
    result = get_client(args).post("v3/backlinks/summary/live", payload)
    summary = result[0] if result else {}
    payload_out = {"target": args.domain, "summary": summary}
    lines = [
        f"Backlink summary for {args.domain}:",
        "",
        f"  Backlinks              : {_fmt_val(summary.get('backlinks'))}",
        f"  Referring domains      : {_fmt_val(summary.get('referring_domains'))}",
        f"  Referring main domains : {_fmt_val(summary.get('referring_main_domains'))}",
        f"  Referring pages        : {_fmt_val(summary.get('referring_pages'))}",
        f"  Broken backlinks       : {_fmt_val(summary.get('broken_backlinks'))}",
        f"  Domain rank            : {_fmt_val(summary.get('rank'))}",
    ]
    emit(args, lines, payload_out)


def cmd_refdomains(args):
    payload = [{
        "target": args.domain,
        "limit": args.limit,
        "order_by": ["rank,desc"],
    }]
    path = "v3/backlinks/referring_domains/live"
    result = get_client(args).post(path, payload)
    items = _result_items(result, path)
    rows = [
        (truncate(i.get("domain"), 40), _fmt_val(i.get("backlinks")), _fmt_val(i.get("rank")))
        for i in items
    ]
    lines = [f"Referring domains for {args.domain} (top {len(rows)} by rank):", ""]
    lines += fmt_table(rows, ["domain", "backlinks", "rank"])
    emit(args, lines, {"target": args.domain, "items": items})


# ---------------------------------------------------------------------------
# Discovery commands (surface demand you didn't seed — counter confirmation bias)
# ---------------------------------------------------------------------------

def cmd_ideas(args):
    """Semantically related keywords that need NOT contain the seed."""
    loc = resolve_location(args.location)
    payload = [{
        "keywords": args.seeds,
        "location_code": loc,
        "language_code": args.language,
        "limit": args.limit,
    }]
    path = "v3/dataforseo_labs/google/keyword_ideas/live"
    result = get_client(args).post(path, payload)
    items = _result_items(result, path)
    rows = []
    for i in items:
        kw = i.get("keyword") or dig(i, "keyword_data.keyword")
        vol = dig(i, "keyword_info.search_volume")
        cpc = dig(i, "keyword_info.cpc")
        intent = dig(i, "search_intent_info.main_intent")
        rows.append((
            truncate(kw, 40),
            vol if vol is not None else "-",
            f"{cpc:.2f}" if _is_number(cpc) else "-",
            intent or "-",
        ))
    rows.sort(key=lambda r: (r[1] if _is_number(r[1]) else -1), reverse=True)
    lines = [f"Keyword ideas related to {args.seeds} [{args.location}] (semantic, not seed-matched):", ""]
    lines += fmt_table(rows, ["keyword", "volume", "cpc", "intent"])
    emit(args, lines, {"seeds": args.seeds, "items": items})


def cmd_related(args):
    """'Searches related to' depth expansion — walk laterally from a seed."""
    loc = resolve_location(args.location)
    payload = [{
        "keyword": args.seed,
        "location_code": loc,
        "language_code": args.language,
        "depth": args.depth,
        "limit": args.limit,
    }]
    path = "v3/dataforseo_labs/google/related_keywords/live"
    result = get_client(args).post(path, payload)
    items = _result_items(result, path)
    rows = []
    for i in items:
        kw = dig(i, "keyword_data.keyword")
        vol = dig(i, "keyword_data.keyword_info.search_volume")
        cpc = dig(i, "keyword_data.keyword_info.cpc")
        rows.append((
            truncate(kw, 45),
            vol if vol is not None else "-",
            f"{cpc:.2f}" if _is_number(cpc) else "-",
        ))
    rows.sort(key=lambda r: (r[1] if _is_number(r[1]) else -1), reverse=True)
    lines = [f"Searches related to '{args.seed}' [{args.location}] (depth {args.depth}):", ""]
    lines += fmt_table(rows, ["keyword", "volume", "cpc"])
    emit(args, lines, {"seed": args.seed, "depth": args.depth, "items": items})


def cmd_intent(args):
    """Classify keywords as informational / navigational / commercial / transactional."""
    payload = [{"keywords": args.keywords, "language_code": args.language}]
    path = "v3/dataforseo_labs/google/search_intent/live"
    result = get_client(args).post(path, payload)
    items = _result_items(result, path)
    rows = []
    for i in items:
        kw = i.get("keyword")
        label = dig(i, "keyword_intent.label")
        prob = dig(i, "keyword_intent.probability")
        rows.append((
            truncate(kw, 45),
            label or "-",
            f"{prob:.0%}" if _is_number(prob) else "-",
        ))
    lines = ["Search intent:", ""]
    lines += fmt_table(rows, ["keyword", "intent", "confidence"])
    emit(args, lines, {"items": items})


# ---------------------------------------------------------------------------
# App Store data (async task_post/task_get) — competition + pain-point signal.
# NOTE: DataForSEO does NOT provide in-store search VOLUME; you get which apps
# rank, their ratings/review counts, and review text.
# ---------------------------------------------------------------------------

def _store_base(args, endpoint):
    store = args.store.lower()
    if store not in ("apple", "google"):
        die("--store must be 'apple' or 'google'")
    return f"v3/app_data/{store}/{endpoint}"


def cmd_appsearch(args):
    """Which apps rank in the store for a query (async)."""
    loc = resolve_location(args.location)
    payload = [{
        "keyword": args.keyword,
        "location_code": loc,
        "language_code": args.language,
        "depth": max(args.limit, 10),
    }]
    base = _store_base(args, "app_searches")
    result = run_task(get_client(args), base, payload, timeout=args.timeout)
    items = _result_items(result, base)
    apps = [i for i in items if i.get("type", "app") != "check_url"][: args.limit]
    rows = []
    for i in apps:
        rating = dig(i, "rating.value")
        votes = _first_not_none(dig(i, "rating.votes_count"), i.get("reviews_count"))
        app_id = _first_not_none(i.get("app_id"), i.get("id"), i.get("bundle_id"))
        rows.append((
            _fmt_val(i.get("rank_absolute")),
            truncate(i.get("title"), 34),
            f"{rating:.1f}" if _is_number(rating) else "-",
            _fmt_val(votes),
            truncate(app_id, 24),
        ))
    lines = [f"Apps ranking for '{args.keyword}' in the {args.store} store [{args.location}]:", ""]
    lines += fmt_table(rows, ["#", "app", "rating", "ratings#", "app_id"])
    emit(args, lines, {"keyword": args.keyword, "store": args.store, "items": apps})


def _review_rating(r):
    rating = r.get("rating", {})
    rv = rating.get("value") if isinstance(rating, dict) else rating
    return rv if _is_number(rv) else None


def cmd_appreviews(args):
    """Mine an app's reviews for pain points (async). app_id from `appsearch`.

    Apple sort_by: most_recent | most_helpful. Google sort_by: most_relevant | newest.
    `--worst` sorts the returned reviews by rating ascending (complaints first) — the
    store-agnostic way to surface pain points regardless of what the API sort supports.
    """
    loc = resolve_location(args.location)
    task = {
        "app_id": args.app_id,
        "location_code": loc,
        "language_code": args.language,
        "depth": args.limit,
    }
    if args.sort:
        task["sort_by"] = args.sort
    base = _store_base(args, "app_reviews")
    result = run_task(get_client(args), base, [task], timeout=args.timeout)
    items = _result_items(result, base)
    reviews = items[: args.limit]
    if args.worst:
        reviews = sorted(
            reviews,
            key=lambda r: ((rv := _review_rating(r)) is None, 0 if rv is None else rv),
        )
    if args.json:
        emit(args, [], {"app_id": args.app_id, "store": args.store, "items": reviews})
        return
    order = "worst-rated first" if args.worst else (args.sort or "default order")
    lines = [f"Reviews for app {args.app_id} ({args.store}, {order}):", ""]
    for r in reviews:
        rv = _review_rating(r)
        stars = ("★" * max(0, min(5, int(rv))) + "☆" * (5 - max(0, min(5, int(rv))))) if rv is not None else "?"
        title = r.get("title") or ""
        raw_text = _first_not_none(r.get("review_text"), r.get("text"))
        text = ("" if raw_text is None else str(raw_text)).strip().replace("\n", " ")
        lines.append(f"{stars}  {truncate(title, 60)}")
        if text:
            lines.append(f"     {truncate(text, 160)}")
    emit(args, lines, {"app_id": args.app_id, "store": args.store, "items": reviews})


# ---------------------------------------------------------------------------
# validate — one-shot market validation (discovery + demand + intent +
# competition), scored. Runs ~5 calls (one async), so it spends more than a
# single command. Deliberately does NOT auto-mine reviews (slow/pricey) — it
# prints the top app_id + a ready `appreviews` command to run next.
# ---------------------------------------------------------------------------

def _bucket(value, table, default):
    """table: list of (min_inclusive, label) high→low. Returns first match."""
    if _is_number(value):
        for lo, label in table:
            if value >= lo:
                return label
    return default


def cmd_validate(args):
    seed = args.seed
    loc = resolve_location(args.location)
    client = get_client(args)

    # 1. Discovery — semantic ideas (carry intent) + related expansion.
    ideas_path = "v3/dataforseo_labs/google/keyword_ideas/live"
    ideas = client.post(
        ideas_path,
        [{"keywords": [seed], "location_code": loc, "language_code": args.language, "limit": args.limit}],
    )
    idea_items = _result_items(ideas, ideas_path)
    related_path = "v3/dataforseo_labs/google/related_keywords/live"
    related = client.post(
        related_path,
        [{"keyword": seed, "location_code": loc, "language_code": args.language, "depth": 2, "limit": args.limit}],
    )
    rel_items = _result_items(related, related_path)

    cand = {}
    for i in idea_items:
        kw = i.get("keyword")
        if not kw:
            continue
        c = cand.setdefault(kw, {})
        c["volume"] = dig(i, "keyword_info.search_volume")
        c["cpc"] = dig(i, "keyword_info.cpc")
        c["intent"] = dig(i, "search_intent_info.main_intent")
    for i in rel_items:
        kw = dig(i, "keyword_data.keyword")
        if not kw:
            continue
        c = cand.setdefault(kw, {})
        if c.get("volume") is None:
            c["volume"] = dig(i, "keyword_data.keyword_info.search_volume")
        if c.get("cpc") is None:
            c["cpc"] = dig(i, "keyword_data.keyword_info.cpc")

    ranked = sorted(
        cand.items(),
        key=lambda kv: (kv[1].get("volume") if _is_number(kv[1].get("volume")) else -1),
        reverse=True,
    )
    top = ranked[:15]

    # 2. Clean intent classification — anchor on the seed plus top discovered terms.
    top_kws = list(dict.fromkeys([seed] + [k for k, _ in top[:9]]))
    intents = {}
    if top_kws:
        intent_path = "v3/dataforseo_labs/google/search_intent/live"
        ir = client.post(
            intent_path,
            [{"keywords": top_kws, "language_code": args.language}],
        )
        for it in _result_items(ir, intent_path):
            intents[it.get("keyword")] = dig(it, "keyword_intent.label")

    # 3. Anchor demand on the seed itself — discovered terms drift off-target.
    sv = client.post(
        "v3/keywords_data/google_ads/search_volume/live",
        [{"keywords": [seed], "location_code": loc, "language_code": args.language}],
    )
    seed_item = sv[0] if sv else {}
    seed_vol = seed_item.get("search_volume")
    seed_cpc = seed_item.get("cpc")

    # 4. SERP on the seed — is the actual query owned by content or apps?
    serp_path = "v3/serp/google/organic/live/advanced"
    serp = client.post(
        serp_path,
        [{"keyword": seed, "location_code": loc, "language_code": args.language, "depth": 10}],
    )
    serp_organic = [x for x in _result_items(serp, serp_path) if x.get("type") == "organic"]
    app_hosts = {"play.google.com", "apps.apple.com", "itunes.apple.com"}
    serp_apps = sum(1 for x in serp_organic if (x.get("domain") or "") in app_hosts)

    # 4. App-store competition (async).
    appbase = _store_base(args, "app_searches")
    apps = run_task(
        client, appbase,
        [{"keyword": seed, "location_code": loc, "language_code": args.language, "depth": max(args.limit, 10)}],
        timeout=args.timeout,
    )
    app_items = _result_items(apps, appbase)
    top_apps = [a for a in app_items if a.get("title")][:10]

    def app_votes(a):
        v = dig(a, "rating.votes_count")
        if _is_number(v):
            return v
        rc = a.get("reviews_count")
        return rc if _is_number(rc) else 0

    max_votes = max((app_votes(a) for a in top_apps), default=0)

    # ---- scoring (transparent heuristics) ----
    vols = [c["volume"] if _is_number(c.get("volume")) else 0 for _, c in top]
    max_vol = max(vols, default=0)
    sum_vol = sum(vols)
    cpcs = [c["cpc"] for _, c in top if _is_number(c.get("cpc")) and c["cpc"] > 0]
    median_cpc = sorted(cpcs)[len(cpcs) // 2] if cpcs else 0.0
    labels = [lbl for lbl in intents.values() if lbl]
    dom_intent = Counter(labels).most_common(1)[0][0] if labels else None

    demand = _bucket(seed_vol, [(5000, "high"), (1000, "moderate"), (100, "low")], "negligible")
    anchor_cpc = seed_cpc if _is_number(seed_cpc) and seed_cpc > 0 else median_cpc
    commercial = _bucket(anchor_cpc, [(2.0, "high"), (0.75, "moderate")], "low")
    appcomp = _bucket(max_votes, [(100000, "entrenched"), (10000, "strong"), (1000, "moderate")], "open (white space)")
    serp_type = "content-dominated (SEO-winnable)" if serp_apps <= 1 else (
        "app-competitive" if serp_apps >= 3 else "mixed")

    seed_vol_display = seed_vol if _is_number(seed_vol) else 0
    flags = []
    if demand in ("negligible", "low"):
        flags.append(f"'{seed}' itself gets {seed_vol_display:,}/mo — category search won't get you found.")
    elif demand == "high":
        flags.append(f"'{seed}' gets {seed_vol_display:,}/mo — real direct demand.")
    if serp_type.startswith("content"):
        flags.append(f"'{truncate(seed, 30)}' SERP is content-dominated — an SEO/content channel is winnable.")
    if appcomp.startswith("open"):
        flags.append("No entrenched app in this exact niche — genuine white space.")
    elif appcomp in ("entrenched", "strong"):
        flags.append(f"Strong app incumbent — up to {max_votes:,} ratings. Needs a sharp wedge.")
    if commercial == "high":
        flags.append("High CPC — willingness to pay is real.")
    elif commercial == "low" and dom_intent == "informational":
        flags.append("Low CPC + informational — free-answer seekers, not buyers.")
    if dom_intent:
        note = {"informational": " (content, not conversion)", "commercial": " (buyers)",
                "transactional": " (buyers)"}.get(dom_intent, "")
        flags.append(f"Dominant intent: {dom_intent}{note}.")

    suggestion = None
    if top_apps:
        aid = _first_not_none(top_apps[0].get("app_id"), top_apps[0].get("id"))
        if aid not in (None, ""):
            suggestion = (f"python3 skills/dataforseo/scripts/cli.py appreviews {aid} "
                          f"--store {args.store} --worst --limit 30"
                          f"   # mine '{truncate(top_apps[0].get('title'), 30)}' for the wedge")

    payload_out = {
        "seed": seed, "location": args.location, "store": args.store,
        "scores": {"demand": demand, "commercial": commercial, "app_competition": appcomp,
                   "serp_type": serp_type, "dominant_intent": dom_intent},
        "signals": {"seed_volume": seed_vol, "seed_cpc": seed_cpc, "cluster_ceiling_volume": max_vol,
                    "sum_top_volume": sum_vol, "median_cpc": round(median_cpc, 2),
                    "serp_apps_in_top10": serp_apps, "max_app_ratings": max_votes},
        "top_keywords": [{"keyword": k, **v, "intent": intents.get(k, v.get("intent"))} for k, v in top],
        "top_apps": top_apps,
        "next": suggestion,
    }
    if args.json:
        emit(args, [], payload_out)
        return

    lines = [
        f"═══ Idea validation: '{seed}'  [{args.location}, {args.store} store] ═══",
        "",
        f"  Seed demand     : {demand}   ('{truncate(seed, 28)}' = {seed_vol_display:,}/mo)",
        f"  Discovery       : {len([v for v in vols if v])} related terms, ceiling {max_vol:,}/mo (breadth; may drift off-target)",
        f"  Commercial      : {commercial}   (CPC ${anchor_cpc:.2f})",
        f"  Dominant intent : {dom_intent or '-'}",
        f"  SERP (the seed) : {serp_type}   ({serp_apps}/10 results are apps)",
        f"  App competition : {appcomp}   (strongest incumbent {max_votes:,} ratings)",
        "",
        "  Read:",
    ]
    lines += [f"   • {f}" for f in flags]
    lines += ["", "  Top demand (discovered — review for off-target semantic matches):", ""]
    krows = [(truncate(k, 40), v.get("volume") if v.get("volume") is not None else "-",
              f"{v['cpc']:.2f}" if _is_number(v.get("cpc")) else "-",
              intents.get(k) or v.get("intent") or "-") for k, v in top]
    lines += fmt_table(krows, ["keyword", "volume", "cpc", "intent"])
    if top_apps:
        lines += ["", "  Incumbent apps:", ""]
        arows = [(_fmt_val(a.get("rank_absolute")), truncate(a.get("title"), 34),
                  f"{dig(a, 'rating.value'):.1f}" if _is_number(dig(a, "rating.value")) else "-",
                  app_votes(a)) for a in top_apps]
        lines += fmt_table(arows, ["#", "app", "rating", "ratings#"])
    if suggestion:
        lines += ["", f"  Next — mine the incumbent's pain points:", f"   $ {suggestion}"]
    emit(args, lines, payload_out)


# ---------------------------------------------------------------------------
# Arg parsing
# ---------------------------------------------------------------------------

def add_common(p, *, location=True, limit_default=10):
    if location:
        p.add_argument("--location", default="nz", help="location alias (nz, us, uk, au, ...) or numeric location_code (default: nz)")
        p.add_argument("--language", default="en", help="language_code (default: en)")
    p.add_argument("--limit", type=int, default=limit_default, help=f"max rows (default: {limit_default})")
    p.add_argument("--json", action="store_true", help="emit raw JSON instead of a table")
    p.add_argument("--login-env", default="DATAFORSEO_LOGIN", help="env var holding the API login")
    p.add_argument("--password-env", default="DATAFORSEO_PASSWORD", help="env var holding the API password")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dataforseo",
        description="Query DataForSEO: SERP, keyword research + discovery, domain/competitor "
                    "analytics, backlinks, and App Store / Play data.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("serp", help="Google organic results for a keyword; --domain to get a site's rank")
    p.add_argument("keyword")
    p.add_argument("--domain", help="report this domain's rank position instead of listing results")
    add_common(p)
    p.set_defaults(func=cmd_serp)

    p = sub.add_parser("volume", help="search volume, CPC, competition for one or more keywords")
    p.add_argument("keywords", nargs="+")
    add_common(p)
    p.set_defaults(func=cmd_volume)

    p = sub.add_parser("suggestions", help="long-tail keyword ideas containing a seed term")
    p.add_argument("seed")
    add_common(p)
    p.set_defaults(func=cmd_suggestions)

    p = sub.add_parser("ranked", help="keywords a domain already ranks for")
    p.add_argument("domain")
    add_common(p)
    p.set_defaults(func=cmd_ranked)

    p = sub.add_parser("competitors", help="domains competing for the same keywords")
    p.add_argument("domain")
    add_common(p)
    p.set_defaults(func=cmd_competitors)

    p = sub.add_parser("domain", help="organic/paid rank overview for a domain")
    p.add_argument("domain")
    add_common(p)
    p.set_defaults(func=cmd_domain)

    p = sub.add_parser("backlinks", help="backlink summary for a domain")
    p.add_argument("domain")
    add_common(p, location=False)
    p.set_defaults(func=cmd_backlinks)

    p = sub.add_parser("refdomains", help="referring domains for a domain")
    p.add_argument("domain")
    add_common(p, location=False)
    p.set_defaults(func=cmd_refdomains)

    # --- Discovery (counter confirmation bias: surface terms you didn't seed) ---
    p = sub.add_parser("ideas", help="semantically related keywords (NOT just seed-matched)")
    p.add_argument("seeds", nargs="+", help="one or more seed keywords")
    add_common(p, limit_default=25)
    p.set_defaults(func=cmd_ideas)

    p = sub.add_parser("related", help="'searches related to' depth expansion from a seed")
    p.add_argument("seed")
    p.add_argument("--depth", type=int, default=2, help="expansion depth 0-4 (default 2; higher=wider, pricier)")
    add_common(p, limit_default=25)
    p.set_defaults(func=cmd_related)

    p = sub.add_parser("intent", help="classify keywords: informational/commercial/transactional")
    p.add_argument("keywords", nargs="+")
    add_common(p)
    p.set_defaults(func=cmd_intent)

    # --- App Store / Play data (async; no in-store search volume exists) ---
    p = sub.add_parser("appsearch", help="which apps rank in a store for a query")
    p.add_argument("keyword")
    p.add_argument("--store", default="apple", help="apple | google (default: apple)")
    p.add_argument("--timeout", type=int, default=180, help="max seconds to poll (default: 180)")
    add_common(p, limit_default=20)
    p.set_defaults(func=cmd_appsearch)

    # --- One-shot idea validation (orchestrates ~5 calls, one async) ---
    p = sub.add_parser("validate", help="score an app/business idea: demand + intent + competition in one pass")
    p.add_argument("seed", help="the idea as a keyword phrase, e.g. \"fruit tree care app\"")
    p.add_argument("--store", default="apple", help="app store for competition check: apple | google (default: apple)")
    p.add_argument("--timeout", type=int, default=200, help="max seconds to poll the app search (default: 200)")
    add_common(p, limit_default=25)
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("appreviews", help="mine an app's reviews for pain points (app_id from appsearch)")
    p.add_argument("app_id")
    p.add_argument("--store", default="apple", help="apple | google (default: apple)")
    p.add_argument("--worst", action="store_true", help="sort returned reviews worst-rated first (pain points)")
    p.add_argument("--sort", help="API sort_by — apple: most_recent|most_helpful; google: most_relevant|newest")
    p.add_argument("--timeout", type=int, default=180, help="max seconds to poll (default: 180)")
    add_common(p, limit_default=50)
    p.set_defaults(func=cmd_appreviews)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
