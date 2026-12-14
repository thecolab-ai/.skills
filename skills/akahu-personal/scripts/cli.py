#!/usr/bin/env python3
import argparse
import csv
import http.client
import io
import json
import os
import re
import stat
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_BASE_URL = "https://api.akahu.io/v1"
ALLOWED_API_HOSTS = {"api.akahu.io"}
MAX_RESPONSE_BYTES = 32 * 1024 * 1024
UA = "thecolab-ai-skills/akahu-personal (+https://github.com/thecolab-ai/.skills)"
ACCOUNT_RE = re.compile(r"\b(?:\d{2}|x{4})-(?:\d{4}|x{4})-(?:\d{6,7}|x{4})-(?:\d{2,4})\b", re.I)
SAFE_METHODS = {"GET"}
MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def die(message, code=1):
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(code)


def env_required(name):
    value = os.environ.get(name)
    if not value:
        die(f"missing {name}; export it before running this authenticated personal-data CLI", code=3)
    return value


def redact_account(value):
    if not isinstance(value, str):
        return value

    def repl(match):
        text = match.group(0)
        tail = text.split("-")[-1]
        return f"xx-xxxx-xxxxxxx-{tail}"

    return ACCOUNT_RE.sub(repl, value)


def redact_obj(obj):
    if isinstance(obj, dict):
        out = {}
        for key, value in obj.items():
            if key in {"formatted_account", "other_account"} and isinstance(value, str):
                out[key] = redact_account(value)
            else:
                out[key] = redact_obj(value)
        return out
    if isinstance(obj, list):
        return [redact_obj(item) for item in obj]
    if isinstance(obj, str):
        return redact_account(obj)
    return obj


def parse_params(params):
    parsed = []
    for item in params or []:
        if "=" not in item:
            die(f"query parameter must be key=value, got: {item}")
        key, value = item.split("=", 1)
        if not key:
            die(f"query parameter key cannot be empty: {item}")
        parsed.append((key, value))
    return parsed


def validate_api_url(url):
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        die("--base-url must be the official Akahu HTTPS API URL")
    if parsed.scheme != "https" or (parsed.hostname or "").lower() not in ALLOWED_API_HOSTS:
        die("--base-url must use the declared Akahu API host api.akahu.io")
    return url.rstrip("/")


class AkahuRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_api_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class AkahuClient:
    def __init__(self, base_url, app_token, user_token):
        self.base_url = validate_api_url(base_url)
        self.app_token = app_token
        self.user_token = user_token

    def request(self, method, path, params=None, json_body=None):
        method = method.upper()
        url = f"{self.base_url}/{path.lstrip('/')}"
        if params:
            query = urllib.parse.urlencode(params)
            if query:
                sep = "&" if "?" in url else "?"
                url = f"{url}{sep}{query}"
        validate_api_url(url)
        body = None
        headers = {
            "Authorization": f"Bearer {self.user_token}",
            "X-Akahu-Id": self.app_token,
            "Accept": "application/json",
            "User-Agent": UA,
        }
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        # Never route personal banking Authorization/X-Akahu-Id credentials through
        # third-party scraping proxies (e.g. FETCH_PROXY/HTTPS_PROXY on HTTP 403).
        opener = urllib.request.build_opener(AkahuRedirectHandler(), urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=30) as resp:
                validate_api_url(resp.geturl())
                raw = resp.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    die(f"Akahu response exceeded {MAX_RESPONSE_BYTES}-byte safety limit", code=6)
                response_body = raw.decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            err_detail = ""
            try:
                err_detail = exc.read(4096).decode("utf-8", "replace").strip()
            except Exception:
                pass
            suffix = f": {err_detail[:300]}" if err_detail else ""
            code = 4 if exc.code in {401, 403, 429} else (5 if exc.code >= 500 else 1)
            die(f"Akahu request failed for {method} {path}: HTTP {exc.code}{suffix}", code=code)
        except (urllib.error.URLError, TimeoutError, http.client.HTTPException, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            die(f"Akahu request failed for {method} {path}: network error: {reason}", code=5)
        if not response_body:
            return None
        try:
            return json.loads(response_body)
        except json.JSONDecodeError as exc:
            die(f"Akahu returned non-JSON for {method} {path}: {exc}", code=6)

    def get(self, path, params=None):
        return self.request("GET", path, params=params)


def get_client(args):
    base_url = validate_api_url(args.base_url)
    return AkahuClient(
        base_url=base_url,
        app_token=env_required(args.app_token_env),
        user_token=env_required(args.user_token_env),
    )


def emit(data, as_json=False):
    if as_json:
        print(json.dumps(data, indent=2, sort_keys=True))
    else:
        print_human(data)


def print_human(data):
    if data is None:
        print("null")
    elif isinstance(data, dict) and "items" in data and isinstance(data["items"], list):
        for item in data["items"]:
            if isinstance(item, dict) and "balance" in item:
                bal = item.get("balance") or {}
                print(f"{item.get('name', item.get('_id'))}: {bal.get('current')} {bal.get('currency', '')} ({item.get('type', '')}, {item.get('formatted_account', '')})")
            elif isinstance(item, dict) and "amount" in item:
                print(f"{item.get('date')} {item.get('amount')} {item.get('type', '')}: {item.get('description', '')}")
            else:
                print(json.dumps(item, sort_keys=True))
    else:
        print(json.dumps(data, indent=2, sort_keys=True))


def maybe_redact(data, raw):
    return data if raw else redact_obj(data)


def limit_items_response(data, limit):
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        clone = dict(data)
        clone["items"] = data["items"][:limit]
        return clone
    return data


def cmd_me(args):
    data = get_client(args).get("/me")
    emit(data, args.json)


def cmd_accounts(args):
    data = get_client(args).get("/accounts")
    emit(maybe_redact(data, args.raw_account_numbers), args.json)


def cmd_transactions(args):
    params = [("limit", str(args.limit))]
    if args.start:
        params.append(("start", args.start))
    if args.end:
        params.append(("end", args.end))
    data = get_client(args).get("/transactions", params=params)
    data = limit_items_response(data, args.limit)
    emit(maybe_redact(data, args.raw_account_numbers), args.json)


def cmd_endpoint(args):
    method = args.method.upper()
    if method not in SAFE_METHODS | MUTATING_METHODS:
        die(f"unsupported method {method}; use one of GET, POST, PUT, PATCH, DELETE")
    if method in MUTATING_METHODS and not args.i_understand_this_can_mutate:
        die(f"{method} can mutate Akahu state or initiate/cancel actions; re-run with --i-understand-this-can-mutate")
    json_body = None
    if args.data_json:
        try:
            json_body = json.loads(args.data_json)
        except json.JSONDecodeError as exc:
            die(f"--data-json is not valid JSON: {exc}")
    elif args.data_file:
        try:
            json_body = json.loads(Path(args.data_file).read_text(encoding="utf-8"))
        except OSError as exc:
            die(f"cannot read --data-file: {exc}")
        except json.JSONDecodeError as exc:
            die(f"--data-file is not valid JSON: {exc}")
    params = parse_params(args.param)
    data = get_client(args).request(method, args.path, params=params, json_body=json_body)
    emit(maybe_redact(data, args.raw_account_numbers), True)


def _reject_unsafe_export_target(target: Path) -> None:
    try:
        st = os.lstat(target)
    except FileNotFoundError:
        return
    if stat.S_ISLNK(st.st_mode):
        die(f"refusing to write private export to symlink: {target}", code=7)
    if not stat.S_ISREG(st.st_mode):
        die(f"refusing to overwrite non-regular file: {target}", code=7)


def write_private_text(path: Path, text: str) -> None:
    target = Path(path)
    _reject_unsafe_export_target(target)

    fd, raw_tmp = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(raw_tmp)
    try:
        os.fchmod(fd, stat.S_IRUSR | stat.S_IWUSR)
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            fd = -1
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        _reject_unsafe_export_target(target)
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if fd >= 0:
            os.close(fd)
        if tmp_path is not None:
            try:
                tmp_path.unlink()
            except OSError:
                pass


def cmd_export(args):
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(mode=stat.S_IRWXU, parents=True, exist_ok=True)
    try:
        os.chmod(out_dir, stat.S_IRWXU)
    except OSError:
        pass

    client = get_client(args)
    tx_payload = client.get("/transactions", [("limit", str(args.limit))])
    if not isinstance(tx_payload, dict) or not isinstance(tx_payload.get("items"), list):
        die("unexpected Akahu /transactions response schema: expected object with items list", code=6)

    datasets = {
        "me.json": client.get("/me"),
        "accounts.json": maybe_redact(client.get("/accounts"), args.raw_account_numbers),
        "transactions_recent.json": maybe_redact(limit_items_response(tx_payload, args.limit), args.raw_account_numbers),
    }
    for filename, data in datasets.items():
        path = out_dir / filename
        write_private_text(path, json.dumps(data, indent=2, sort_keys=True))

    tx_items = datasets["transactions_recent.json"].get("items", [])
    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow(["date", "account_id", "amount", "balance", "type", "description", "merchant", "category_group", "category"])
    for tx in tx_items:
        if not isinstance(tx, dict):
            continue
        category = tx.get("category") or {}
        group = ((category.get("groups") or {}).get("personal_finance") or {}).get("name")
        writer.writerow([
            tx.get("date"),
            tx.get("_account"),
            tx.get("amount"),
            tx.get("balance"),
            tx.get("type"),
            tx.get("description"),
            (tx.get("merchant") or {}).get("name"),
            group,
            category.get("name"),
        ])
    csv_path = out_dir / "transactions_recent.csv"
    write_private_text(csv_path, csv_buf.getvalue())
    print(json.dumps({"out_dir": str(out_dir), "files": sorted(datasets.keys()) + ["transactions_recent.csv"]}, indent=2))


def add_common(parser):
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="Akahu API base URL")
    parser.add_argument("--app-token-env", default="AKAHU_APP_TOKEN", help="environment variable holding the App ID Token")
    parser.add_argument("--user-token-env", default="AKAHU_USER_TOKEN", help="environment variable holding the User Access Token")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Akahu Personal App CLI for user-owned banking data")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("me", help="fetch /me")
    add_common(p)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_me)

    p = sub.add_parser("accounts", help="fetch accounts and balances")
    add_common(p)
    p.add_argument("--json", action="store_true")
    p.add_argument("--raw-account-numbers", action="store_true", help="do not redact account numbers")
    p.set_defaults(func=cmd_accounts)

    p = sub.add_parser("transactions", help="fetch recent transactions")
    add_common(p)
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--start", help="exclusive ISO start timestamp/date query parameter")
    p.add_argument("--end", help="inclusive ISO end timestamp/date query parameter")
    p.add_argument("--json", action="store_true")
    p.add_argument("--raw-account-numbers", action="store_true", help="do not redact account numbers")
    p.set_defaults(func=cmd_transactions)

    p = sub.add_parser("endpoint", help="call any Akahu API path with Personal App auth")
    add_common(p)
    p.add_argument("path", help="API path, e.g. /accounts/{id}/transactions/pending")
    p.add_argument("--method", default="GET", help="HTTP method: GET, POST, PUT, PATCH, DELETE")
    p.add_argument("--param", action="append", default=[], help="query parameter as key=value; repeatable")
    p.add_argument("--data-json", help="JSON request body for POST/PUT/PATCH")
    p.add_argument("--data-file", help="path to JSON request body for POST/PUT/PATCH")
    p.add_argument("--raw-account-numbers", action="store_true", help="do not redact account numbers")
    p.add_argument("--json", action="store_true", help="accepted for consistency; endpoint output is always JSON")
    p.add_argument("--i-understand-this-can-mutate", action="store_true", help="required for POST/PUT/PATCH/DELETE")
    p.set_defaults(func=cmd_endpoint)

    p = sub.add_parser("export", help="write private JSON/CSV exports")
    add_common(p)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--limit", type=int, default=100)
    p.add_argument("--raw-account-numbers", action="store_true", help="do not redact account numbers")
    p.add_argument("--json", action="store_true", help="accepted for consistency; export summary is always JSON")
    p.set_defaults(func=cmd_export)

    args = parser.parse_args(argv)
    if hasattr(args, "limit") and args.limit < 1:
        die("--limit must be >= 1")
    if getattr(args, "data_json", None) and getattr(args, "data_file", None):
        die("use only one of --data-json or --data-file")
    args.func(args)


if __name__ == "__main__":
    main()
