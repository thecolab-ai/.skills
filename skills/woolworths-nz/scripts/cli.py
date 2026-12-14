#!/usr/bin/env python3
"""Woolworths NZ product and optional personal-account CLI.

Public product lookup is stdlib-only. Account commands are registered only when
the caller supplies Woolworths credentials; browser-assisted login is isolated
to ``browser_auth.py`` and persists cookies, never the password.
"""

from __future__ import annotations

import argparse
import email.utils
import hashlib
import html
import http.cookies
import json
import math
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, NoReturn

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import graphql_api  # noqa: E402

BASE_WEB = "https://www.woolworths.co.nz"
BASE_API = BASE_WEB + "/api/v1"
UA = os.environ.get(
    "WOOLWORTHS_NZ_USER_AGENT",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36",
)
UI_VER = os.environ.get("WOOLWORTHS_NZ_UI_VER", "7.76.44")
ACCOUNT_USER_KEYS = ("WOOLWORTHS_USERNAME", "WOOLWORTHS_EMAIL")
ACCOUNT_SIGNIN_ENV = "WOOLWORTHS_PASSWORD"
SESSION_COOKIE_DOMAINS = {
    "woolworths.co.nz",
    ".woolworths.co.nz",
    "www.woolworths.co.nz",
}


def credential_value(keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = os.environ.get(key)
        if value:
            return value
    return None


def account_credentials() -> tuple[str, str] | None:
    username = credential_value(ACCOUNT_USER_KEYS)
    password = os.environ.get(ACCOUNT_SIGNIN_ENV)
    return (username, password) if username and password else None


def account_commands_enabled(env: Any = None) -> bool:
    source = os.environ if env is None else env
    username = any(source.get(key) for key in ACCOUNT_USER_KEYS)
    return bool(username and source.get(ACCOUNT_SIGNIN_ENV))


def account_cache_key(username: str | None = None) -> str | None:
    value = username or credential_value(ACCOUNT_USER_KEYS)
    if not value:
        return None
    normalized = value.strip().lower().encode("utf-8")
    return hashlib.sha256(normalized).hexdigest()


def authenticated_user(data: Any) -> bool:
    return bool(
        isinstance(data, dict)
        and (
            data.get("isAuthenticated")
            or data.get("isLoggedIn")
            or data.get("isShopper")
            or data.get("shopper")
        )
    )


def session_file() -> pathlib.Path:
    override = os.environ.get("WOOLWORTHS_SESSION_FILE")
    if override:
        return pathlib.Path(override).expanduser()
    state_home = pathlib.Path(
        os.environ.get("XDG_STATE_HOME", pathlib.Path.home() / ".local/state")
    )
    return state_home / "woolworths-nz" / "cookies.json"


def die(message: str, code: int = 1) -> NoReturn:
    print(f"woolworths-nz: {message}", file=sys.stderr)
    raise SystemExit(code)


# Akamai's edge "Access Denied" page is a tiny HTML document (a few hundred
# bytes). Anything much larger is a real upstream error page, not the wall.
AKAMAI_DENIAL_MAX_BYTES = 4096
_HTML_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title\s*>", re.IGNORECASE | re.DOTALL)
_HTML_H1_RE = re.compile(r"<h1[^>]*>(.*?)</h1\s*>", re.IGNORECASE | re.DOTALL)
_AKAMAI_REFERENCE_RE = re.compile(r"reference\s*#\s*[0-9a-f]+\.[0-9a-f.]+", re.IGNORECASE)


def _heading_says_access_denied(pattern: re.Pattern[str], page: str) -> bool:
    match = pattern.search(page)
    if not match:
        return False
    return " ".join(match.group(1).split()).lower() == "access denied"


def looks_like_akamai_denial(raw: bytes) -> bool:
    """True only for Akamai's edge Access Denied page, never a normal page.

    Akamai entity-encodes its template (``Reference&#32;&#35;18&#46;…``,
    ``errors&#46;edgesuite&#46;net``), so markers are matched after
    ``html.unescape``. A vendor string merely appearing somewhere in a page is
    not enough: the body must be a short, non-JSON document whose title or
    top-level heading is "Access Denied" and that carries Akamai's reference
    id or edgesuite error link.
    """
    if not raw or len(raw) > AKAMAI_DENIAL_MAX_BYTES:
        return False
    page = html.unescape(raw.decode("utf-8", "replace")).strip()
    if page[:1] in ("{", "["):
        return False
    if not (
        _heading_says_access_denied(_HTML_TITLE_RE, page)
        or _heading_says_access_denied(_HTML_H1_RE, page)
    ):
        return False
    return bool(
        _AKAMAI_REFERENCE_RE.search(page) or "errors.edgesuite.net" in page.lower()
    )


def _is_akamai_block(exc: BaseException) -> bool:
    cause = exc.__cause__
    if not isinstance(cause, urllib.error.HTTPError):
        return False
    if cause.code in (403, 406, 429, 451):
        return True
    if cause.code != 500:
        return False
    try:
        raw = cause.read(AKAMAI_DENIAL_MAX_BYTES + 1)
    except Exception:
        return False
    return looks_like_akamai_denial(raw)


def request_json(
    path: str, params: dict[str, Any] | None = None, timeout: int = 20
) -> Any:
    url = BASE_API + path
    if params:
        clean = {k: str(v) for k, v in params.items() if v is not None}
        url += "?" + urllib.parse.urlencode(clean)
    headers = {
        "X-Requested-With": "OnlineShopping.WebApp",
        "X-UI-Ver": UI_VER,
        "Referer": BASE_WEB + "/",
        "Origin": BASE_WEB,
    }
    try:
        body, _ct, _final = nzfetch.fetch_bytes(
            url,
            timeout=timeout,
            headers=headers,
            accept="application/json, text/plain, */*",
            allowed_hosts={"www.woolworths.co.nz"},
        )
        raw = body.decode("utf-8", "replace")
        return json.loads(raw) if raw else None
    except nzfetch.Blocked as e:
        die(f"blocked: network error: {e}", 4)
    except nzfetch.FetchError as e:
        if _is_akamai_block(e):
            die(f"blocked: Akamai Access Denied ({e})", 4)
        die(f"network error: {e}", 5)
    except json.JSONDecodeError as e:
        die(f"invalid JSON from {url}: {e}", 6)


def graphql_json(payload: dict[str, Any], timeout: int = 20) -> Any:
    operation = payload.get("operationName")
    if operation not in graphql_api.PUBLIC_OPERATIONS:
        die("unsafe public GraphQL operation")
    url = BASE_WEB + graphql_api.GRAPHQL_PATH
    url += "?" + urllib.parse.urlencode({"op-name": operation})
    headers = {
        "Content-Type": "application/json",
        "Origin": BASE_WEB,
        "Referer": BASE_WEB + "/",
        "WNZX-Operation-Name": str(operation),
    }
    try:
        return nzfetch.fetch_json(
            url,
            timeout=timeout,
            headers=headers,
            data=json.dumps(payload, allow_nan=False).encode("utf-8"),
            method="POST",
            allowed_hosts={"www.woolworths.co.nz"},
        )
    except nzfetch.Blocked as exc:
        die(f"blocked: network error: {exc}", 4)
    except nzfetch.FetchError as exc:
        if _is_akamai_block(exc):
            die(f"blocked: Akamai Access Denied ({exc})", 4)
        die(f"network error: {exc}", 5)


def load_session_cookies() -> list[dict[str, Any]]:
    path = session_file()
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        die(f"could not read session cache {path}: {exc}")
    expected_account = account_cache_key()
    if (
        not isinstance(payload, dict)
        or payload.get("schema_version") != "1"
        or not expected_account
        or payload.get("account_hash") != expected_account
    ):
        # Legacy, malformed, or differently-bound caches must never be reused.
        return []
    cookies = payload.get("cookies")
    if not isinstance(cookies, list):
        return []
    return [
        item
        for item in cookies
        if isinstance(item, dict)
        and item.get("name")
        and str(item.get("domain", "")).lower() in SESSION_COOKIE_DOMAINS
    ]


def session_cookie_header(cookies: list[dict[str, Any]]) -> str:
    return "; ".join(f"{item['name']}={item.get('value', '')}" for item in cookies)


def xsrf_token(cookies: list[dict[str, Any]]) -> str | None:
    for item in cookies:
        if item.get("name") == "XSRF-TOKEN":
            return urllib.parse.unquote(str(item.get("value", "")))
    return None


def save_session_cookies(cookies: list[dict[str, Any]]) -> None:
    credentials = account_credentials()
    if not credentials:
        die(
            "account commands require WOOLWORTHS_USERNAME (or WOOLWORTHS_EMAIL) "
            "and WOOLWORTHS_PASSWORD",
            2,
        )
    try:
        from browser_auth import _save_cookies
    except ImportError:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        from browser_auth import _save_cookies
    _save_cookies(session_file(), cookies, credentials[0])


def response_set_cookie_headers(headers: Any) -> list[str]:
    if headers is None:
        return []
    getter = getattr(headers, "get_all", None)
    if callable(getter):
        values = getter("Set-Cookie") or []
        return [str(value) for value in values]
    value = headers.get("Set-Cookie") if hasattr(headers, "get") else None
    return [str(value)] if value else []


def cookie_expiry_epoch(value: str) -> float | None:
    if not value:
        return None
    try:
        parsed = email.utils.parsedate_to_datetime(value)
        return parsed.timestamp()
    except (TypeError, ValueError, OverflowError):
        return None


def merge_response_cookies(
    cookies: list[dict[str, Any]],
    headers: Any,
) -> tuple[list[dict[str, Any]], bool]:
    merged = [dict(item) for item in cookies]
    changed = False
    for raw_header in response_set_cookie_headers(headers):
        parsed = http.cookies.SimpleCookie()
        try:
            parsed.load(raw_header)
        except http.cookies.CookieError:
            continue
        for name, morsel in parsed.items():
            domain = str(morsel["domain"] or "www.woolworths.co.nz").lower()
            if domain not in SESSION_COOKIE_DOMAINS:
                continue
            path = str(morsel["path"] or "/")
            existing = [
                item
                for item in merged
                if item.get("name") == name and str(item.get("path") or "/") == path
            ]
            max_age = str(morsel["max-age"] or "")
            should_remove = morsel.value == "" or max_age == "0"
            if should_remove:
                if existing:
                    merged = [
                        item
                        for item in merged
                        if not (
                            item.get("name") == name
                            and str(item.get("path") or "/") == path
                        )
                    ]
                    changed = True
                continue

            updated: dict[str, Any] = {
                "name": name,
                "value": morsel.value,
                "domain": domain,
                "path": path,
                "secure": bool(morsel["secure"]),
                "httpOnly": bool(morsel["httponly"]),
            }
            same_site = str(morsel["samesite"] or "").capitalize()
            if same_site in {"Strict", "Lax", "None"}:
                updated["sameSite"] = same_site
            expires = cookie_expiry_epoch(str(morsel["expires"] or ""))
            if expires is not None:
                updated["expires"] = expires
            if existing != [updated]:
                merged = [
                    item
                    for item in merged
                    if not (
                        item.get("name") == name
                        and str(item.get("path") or "/") == path
                    )
                ]
                merged.append(updated)
                changed = True
    return merged, changed


def update_session_from_response(
    cookies: list[dict[str, Any]],
    headers: Any,
) -> list[dict[str, Any]]:
    updated, changed = merge_response_cookies(cookies, headers)
    if changed:
        save_session_cookies(updated)
    return updated


def account_headers(
    cookies: list[dict[str, Any]], *, mutation: bool = False
) -> dict[str, str]:
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "X-Requested-With": "OnlineShopping.WebApp",
        "X-UI-Ver": UI_VER,
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "Expires": "Sat, 01 Jan 2000 00:00:00 GMT",
        "Referer": BASE_WEB + "/",
        "Origin": BASE_WEB,
        "User-Agent": UA,
        "Cookie": session_cookie_header(cookies),
    }
    if mutation:
        token = xsrf_token(cookies)
        if token:
            headers["X-XSRF-TOKEN"] = token
    return headers


def refresh_account_cookies(
    cookies: list[dict[str, Any]],
    *,
    retry_auth: bool = True,
) -> list[dict[str, Any]]:
    request = urllib.request.Request(
        BASE_API + "/bff/get-user",
        headers=account_headers(cookies),
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            refreshed = update_session_from_response(
                cookies, getattr(response, "headers", None)
            )
            raw = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        update_session_from_response(cookies, getattr(exc, "headers", None))
        if exc.code in (401, 403) and retry_auth:
            return refresh_account_cookies(
                ensure_account_session(force=True),
                retry_auth=False,
            )
        die(f"Woolworths session refresh failed (HTTP {exc.code})")
    except urllib.error.URLError as exc:
        die(f"network error while refreshing Woolworths session: {exc.reason}")
    try:
        payload = json.loads(raw) if raw else None
    except json.JSONDecodeError:
        die("Woolworths returned a non-JSON session refresh response; run `auth login`")
    if not authenticated_user(payload):
        if retry_auth:
            return refresh_account_cookies(
                ensure_account_session(force=True),
                retry_auth=False,
            )
        die("Woolworths session refresh did not authenticate; run `auth login`")
    return refreshed


def browser_login(*, headed: bool = False) -> dict[str, Any]:
    credentials = account_credentials()
    if not credentials:
        die(
            "account commands require WOOLWORTHS_USERNAME (or WOOLWORTHS_EMAIL) "
            "and WOOLWORTHS_PASSWORD",
            2,
        )
    try:
        from browser_auth import login_and_save
    except ImportError:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        try:
            from browser_auth import login_and_save
        except ImportError as exc:
            die(f"browser login helper is unavailable: {exc}")
    try:
        return login_and_save(
            credentials[0],
            credentials[1],
            session_file(),
            headed=headed,
        )
    except RuntimeError as exc:
        die(str(exc))


def ensure_account_session(
    *, force: bool = False, headed: bool = False
) -> list[dict[str, Any]]:
    cookies = [] if force else load_session_cookies()
    if cookies:
        return cookies
    browser_login(headed=headed)
    cookies = load_session_cookies()
    if not cookies:
        die("login completed without a reusable Woolworths session")
    return cookies


def account_api(
    method: str,
    path: str,
    data: Any = None,
    *,
    params: dict[str, Any] | None = None,
    retry_auth: bool = True,
    allow_login: bool = True,
) -> Any:
    if not path.startswith("/") or path.startswith("//"):
        die("unsafe account API path")
    url = BASE_API + path
    if params:
        clean = {key: str(value) for key, value in params.items() if value is not None}
        if clean:
            url += "?" + urllib.parse.urlencode(clean)
    request_method = method.upper()
    if allow_login:
        cookies = ensure_account_session()
    else:
        cookies = load_session_cookies()
        if not cookies:
            return None
    if request_method in {"POST", "PUT", "PATCH", "DELETE"}:
        # Woolworths refreshes Akamai/session cookies on ordinary account reads.
        # Refresh them before a mutation so the first write in a new CLI process
        # does not use the login-time cookie snapshot. The mutation itself is
        # still sent exactly once unless the server definitively rejects auth.
        cookies = refresh_account_cookies(cookies)
    headers = account_headers(
        cookies,
        mutation=request_method in {"POST", "PUT", "PATCH", "DELETE"},
    )
    body = None
    if data is not None:
        body = json.dumps(data, allow_nan=False).encode("utf-8")
    if request_method in {"POST", "PUT", "PATCH", "DELETE"}:
        token = xsrf_token(cookies)
        if not token:
            if retry_auth:
                ensure_account_session(force=True)
                return account_api(method, path, data, params=params, retry_auth=False)
            die("authenticated session is missing the XSRF token; run `auth login`")
    request = urllib.request.Request(
        url, data=body, headers=headers, method=request_method
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            update_session_from_response(cookies, getattr(response, "headers", None))
            raw = response.read().decode("utf-8", "replace")
            if not raw:
                return None
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                if request_method == "GET" and retry_auth and allow_login:
                    ensure_account_session(force=True)
                    return account_api(
                        method, path, data, params=params, retry_auth=False
                    )
                if request_method == "GET" and not allow_login:
                    return None
                if request_method != "GET":
                    die(
                        "Woolworths returned a non-JSON response after an account "
                        "mutation; the result is uncertain and was not retried. "
                        "Inspect the list or trolley before retrying."
                    )
                die("Woolworths returned a non-JSON account response; run `auth login`")
    except urllib.error.HTTPError as exc:
        update_session_from_response(cookies, getattr(exc, "headers", None))
        if exc.code in (401, 403) and retry_auth and allow_login:
            ensure_account_session(force=True)
            return account_api(method, path, data, params=params, retry_auth=False)
        if exc.code in (401, 403) and not allow_login:
            return None
        detail = ""
        try:
            payload = json.loads(exc.read().decode("utf-8", "replace"))
            if isinstance(payload, dict):
                detail = str(
                    payload.get("message")
                    or payload.get("Message")
                    or payload.get("title")
                    or ""
                )
        except Exception:
            pass
        suffix = f": {detail}" if detail else ""
        die(f"Woolworths account request failed (HTTP {exc.code}){suffix}")
    except urllib.error.URLError as exc:
        die(f"network error: {exc.reason}")


def account_graphql(
    payload: dict[str, Any], *, mutation: bool = False, retry_auth: bool = True
) -> Any:
    operation = payload.get("operationName")
    allowed = (
        graphql_api.ACCOUNT_MUTATION_OPERATIONS
        if mutation
        else graphql_api.ACCOUNT_QUERY_OPERATIONS
    )
    if operation not in allowed:
        die("unsafe account GraphQL operation")
    cookies = ensure_account_session()
    if mutation:
        cookies = refresh_account_cookies(cookies)
        if not xsrf_token(cookies):
            if retry_auth:
                ensure_account_session(force=True)
                return account_graphql(payload, mutation=True, retry_auth=False)
            die("authenticated session is missing the XSRF token; run `auth login`")
    headers = account_headers(cookies, mutation=mutation)
    headers["WNZX-Operation-Name"] = str(operation)
    url = BASE_WEB + graphql_api.GRAPHQL_PATH
    url += "?" + urllib.parse.urlencode({"op-name": operation})
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, allow_nan=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            update_session_from_response(cookies, getattr(response, "headers", None))
            raw = response.read().decode("utf-8", "replace")
            if not raw:
                if mutation:
                    die(
                        "Woolworths returned an empty response after a trolley "
                        "mutation; inspect the trolley before retrying."
                    )
                die("Woolworths returned an empty trolley response")
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                if mutation:
                    die(
                        "Woolworths returned a non-JSON response after a trolley "
                        "mutation; inspect the trolley before retrying."
                    )
                die("Woolworths returned a non-JSON trolley response; run `auth login`")
    except urllib.error.HTTPError as exc:
        update_session_from_response(cookies, getattr(exc, "headers", None))
        if exc.code in (401, 403) and retry_auth:
            ensure_account_session(force=True)
            return account_graphql(payload, mutation=mutation, retry_auth=False)
        if exc.code in (401, 403):
            die("Woolworths rejected the session after refresh; run `auth login`")
        die(f"Woolworths GraphQL request failed (HTTP {exc.code})")
    except urllib.error.URLError as exc:
        die(f"network error: {exc.reason}")


def parse_graphql(call, payload: Any, **kwargs: Any) -> Any:
    try:
        return call(payload, **kwargs)
    except graphql_api.GraphQLContractError as exc:
        die(f"Woolworths GraphQL contract error: {exc}", 6)


def positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("value must be an integer")
    if parsed < 1:
        raise argparse.ArgumentTypeError("value must be at least 1")
    return parsed


def positive_quantity(value: str) -> float:
    try:
        quantity = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("quantity must be numeric")
    if not math.isfinite(quantity) or quantity <= 0:
        raise argparse.ArgumentTypeError("quantity must be finite and greater than 0")
    return int(quantity) if quantity.is_integer() else quantity


def nonempty_name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise argparse.ArgumentTypeError("list name cannot be empty")
    if len(cleaned) > 100:
        raise argparse.ArgumentTypeError("list name must be at most 100 characters")
    return cleaned


def confidence(value: str) -> float:
    try:
        parsed = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("confidence must be numeric")
    if not 0 <= parsed <= 1:
        raise argparse.ArgumentTypeError("confidence must be between 0 and 1")
    return parsed


def money(value: Any) -> str:
    if value is None:
        return "-"
    try:
        return f"${float(value):.2f}"
    except Exception:
        return str(value)


def nested(data: dict[str, Any], *keys: str, default: Any = None) -> Any:
    cur: Any = data
    for key in keys:
        if not isinstance(cur, dict):
            return default
        cur = cur.get(key)
    return default if cur is None else cur


def category_from(item: dict[str, Any]) -> str:
    breadcrumb = item.get("breadcrumb") or {}
    parts: list[str] = []
    for key in ("department", "aisle", "shelf"):
        name = nested(breadcrumb, key, "name")
        if name:
            parts.append(str(name))
    if parts:
        return " / ".join(parts)
    departments = item.get("departments") or []
    if departments and isinstance(departments[0], dict):
        return departments[0].get("name") or ""
    return ""


def parse_product(item: dict[str, Any]) -> dict[str, Any]:
    price = item.get("price") or {}
    size = item.get("size") or {}
    images_raw = item.get("images") or {}
    if isinstance(images_raw, dict):
        image = images_raw.get("big") or images_raw.get("small")
    elif isinstance(images_raw, list) and images_raw:
        first_image = images_raw[0]
        image = (
            first_image.get("url")
            if isinstance(first_image, dict)
            else str(first_image)
        )
    else:
        image = None
    sale_price = price.get("salePrice")
    original_price = price.get("originalPrice")
    is_special = bool(price.get("isSpecial") or price.get("isClubPrice"))
    return {
        "sku": str(item.get("sku") or ""),
        "name": item.get("name") or "",
        "brand": item.get("brand") or "",
        "barcode": item.get("barcode") or "",
        "slug": item.get("slug") or "",
        "price": original_price,
        "sale_price": sale_price,
        "save_price": price.get("savePrice"),
        "save_percentage": price.get("savePercentage"),
        "is_special": is_special,
        "is_club_price": bool(price.get("isClubPrice")),
        "unit": item.get("unit") or "Each",
        "selected_purchasing_unit": item.get("selectedPurchasingUnit"),
        "size": size.get("volumeSize") or "",
        "package_type": size.get("packageType"),
        "cup_price": size.get("cupPrice"),
        "cup_measure": size.get("cupMeasure"),
        "category": category_from(item),
        "supports_dual_pricing": bool(item.get("supportsBothEachAndKgPricing")),
        "average_weight_per_unit": item.get("averageWeightPerUnit"),
        "average_price_per_each": price.get("averagePricePerSingleUnit"),
        "purchasing_unit_price": price.get("purchasingUnitPrice"),
        "image": image or item.get("imageUrl") or item.get("bigImageUrl"),
        "source_url": BASE_WEB
        + "/shop/productdetails/"
        + str(item.get("sku") or "")
        + "/"
        + str(item.get("slug") or ""),
    }


def product_items(payload: Any) -> list[dict[str, Any]]:
    items = nested(payload or {}, "products", "items", default=[])
    out = []
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict) and item.get("type", "Product") == "Product":
            p = parse_product(item)
            if p["sku"] and p["name"]:
                out.append(p)
    return out


def products_query(
    target: str,
    *,
    search: str | None = None,
    category_id: str | None = None,
    limit: int = 10,
    page: int = 1,
) -> dict[str, Any]:
    mode = {
        "search": "keyword",
        "browse": "category",
        "specials": "specials",
    }.get(target)
    if not mode:
        die(f"unsupported product query target: {target}")
    if page < 1:
        die("--page must be at least 1", 2)
    if limit < 1:
        die("--limit must be at least 1", 2)
    value = category_id if mode == "category" else search
    started = time.perf_counter()
    request = graphql_api.product_search_request(
        mode=mode,
        value=value,
        page=page,
        limit=min(limit, 48),
    )
    parsed = parse_graphql(graphql_api.parse_product_search, graphql_json(request))
    products = parsed["products"][:limit]
    elapsed_ms = round((time.perf_counter() - started) * 1000)
    return {
        "target": target,
        "query": search,
        "category_id": category_id,
        "count": len(products),
        "elapsed_ms": elapsed_ms,
        "products": products,
        "raw_total": parsed.get("total"),
        "page": parsed.get("page"),
        "page_size": parsed.get("page_size"),
        "total_pages": parsed.get("total_pages"),
    }


def cmd_search(args: argparse.Namespace) -> None:
    data = products_query(
        "search",
        search=args.query,
        limit=args.limit,
        page=args.page,
    )
    if args.size:
        needle = args.size.lower()
        data["products"] = [
            p for p in data["products"] if needle in (p.get("size") or "").lower()
        ]
        data["count"] = len(data["products"])
    emit(data, args.json)


def cmd_specials(args: argparse.Namespace) -> None:
    if args.page < 1:
        die("--page must be at least 1", 2)
    if args.limit < 1:
        die("--limit must be at least 1", 2)
    if args.query:
        fetch_size = min(48, max(24, args.limit * 4))
        request = graphql_api.product_search_request(
            mode="keyword-specials",
            value=args.query,
            page=args.page,
            limit=fetch_size,
        )
        started = time.perf_counter()
        parsed = parse_graphql(graphql_api.parse_product_search, graphql_json(request))
        products = [
            product
            for product in parsed["products"]
            if product.get("is_special") or product.get("is_club_price")
        ][: args.limit]
        data = {
            "target": "specials",
            "query": args.query,
            "count": len(products),
            "elapsed_ms": round((time.perf_counter() - started) * 1000),
            "products": products,
            "raw_total": parsed.get("total"),
            "page": parsed.get("page"),
            "page_size": parsed.get("page_size"),
            "total_pages": parsed.get("total_pages"),
        }
    else:
        data = products_query(
            "specials",
            limit=args.limit,
            page=args.page,
        )
    emit(data, args.json)


def cmd_browse(args: argparse.Namespace) -> None:
    data = products_query(
        "browse",
        category_id=args.category_id,
        limit=args.limit,
        page=args.page,
    )
    emit(data, args.json)


def cmd_product(args: argparse.Namespace) -> None:
    products = []
    started = time.perf_counter()
    for sku in args.skus:
        request = graphql_api.product_detail_request(str(sku))
        payload = graphql_json(request)
        products.append(parse_graphql(graphql_api.parse_product_detail, payload))
    data = {
        "count": len(products),
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "products": products,
    }
    emit(data, args.json)


def cmd_categories(args: argparse.Namespace) -> None:
    request = graphql_api.categories_request(args.category_key)
    payload = graphql_json(request)
    data = parse_graphql(graphql_api.parse_categories, payload)
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
        return
    children = data.get("children") if isinstance(data, dict) else None
    for category in children or []:
        if isinstance(category, dict):
            print(f"{category.get('key')}  {category.get('name')}")


def price_label(p: dict[str, Any]) -> str:
    original = p.get("price")
    sale = p.get("sale_price")
    if (p.get("is_special") or p.get("is_club_price")) and sale is not None and sale != original:
        label = f"{money(sale)} special"
        if original is not None:
            label += f" (was {money(original)})"
        if p.get("is_club_price"):
            label += " club"
        return label
    return money(sale if sale is not None else original)


def print_products(data: dict[str, Any]) -> None:
    label = data.get("query") or data.get("target") or "products"
    print(f"{label}: {data.get('count', 0)} products ({data.get('elapsed_ms')} ms)")
    total = data.get("raw_total")
    if total is not None:
        print(f"Total products from source: {total}")
    print()
    for p in data.get("products") or []:
        bits = []
        size = p.get("size") or ""
        if size:
            bits.append(str(size))
        if p.get("package_type"):
            bits.append(str(p["package_type"]))
        bits.append(price_label(p))

        print(
            f"{p.get('sku'):>8}  {p.get('brand', '').title()} {p.get('name', '').title()}".strip()
        )
        print("          " + " | ".join(x for x in bits if x))
        if p.get("cup_price") and p.get("cup_measure"):
            print(
                f"          unit: {money(p.get('cup_price'))} per {p.get('cup_measure')}"
            )
        if p.get("category"):
            print(f"          category: {p.get('category')}")
        if p.get("supports_dual_pricing"):
            avg = p.get("average_weight_per_unit")
            print(
                "          purchase options: Each or Kg"
                + (f"; avg wt {avg}kg" if avg else "")
            )
        print()


def emit(data: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        print_products(data)


def emit_json_or_summary(data: Any, as_json: bool, label: str) -> None:
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
        return
    if isinstance(data, list):
        print(f"{len(data)} {label}")
        for item in data:
            if isinstance(item, dict):
                ident = first_value(item, "id", "listId", "orderId", "sku")
                name = first_value(item, "name", "listName", "title", "productName")
                count = first_value(item, "itemCount", "totalItems", "count")
                values = [
                    value for value in (ident, name, count) if value not in (None, "")
                ]
                print("  " + "  ".join(str(value) for value in values))
            else:
                print(f"  {item}")
        return
    if isinstance(data, dict):
        records = records_from(
            data, "savedLists", "items", "orders", "products", "results"
        )
        if records:
            emit_json_or_summary(records, False, label)
            return
        print(f"{label}: ok")
        for key in ("id", "listId", "orderId", "name", "listName", "message"):
            if data.get(key) not in (None, ""):
                print(f"  {key}: {data[key]}")
        return
    print(f"{label}: ok")


def first_value(data: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = data.get(key)
        if value not in (None, ""):
            return value
    return None


def records_from(data: Any, *keys: str) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        for key in keys:
            value = data.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
            if isinstance(value, dict):
                nested_items = value.get("items")
                if isinstance(nested_items, list):
                    return [item for item in nested_items if isinstance(item, dict)]
    return []


def cmd_auth_login(args: argparse.Namespace) -> None:
    result = browser_login(headed=args.headed)
    print(f"Authenticated Woolworths session saved to {result['session_file']}")


def cmd_auth_status(args: argparse.Namespace) -> None:
    path = session_file()
    if not path.exists():
        if args.json:
            print(
                json.dumps(
                    {
                        "session_file": str(path),
                        "cached": False,
                        "authenticated": False,
                    },
                    indent=2,
                    allow_nan=False,
                )
            )
        else:
            print("No cached Woolworths session")
        return
    data = account_api("GET", "/bff/get-user", retry_auth=False, allow_login=False)
    is_authenticated = authenticated_user(data)
    if args.json:
        safe = {
            "session_file": str(path),
            "cached": True,
            "authenticated": is_authenticated,
        }
        print(json.dumps(safe, indent=2, allow_nan=False))
    else:
        if not is_authenticated:
            die("cached Woolworths session is not authenticated; run `auth login`")
        print(f"Woolworths session is valid ({path})")


def cmd_auth_logout(_args: argparse.Namespace) -> None:
    path = session_file()
    if path.exists():
        path.unlink()
        print(f"Removed local Woolworths session cache {path}")
    else:
        print("No cached Woolworths session")


def cmd_orders(args: argparse.Namespace) -> None:
    data = account_api(
        "GET",
        "/shoppers/my/past-orders",
        params={"page": args.page, "dateFilter": args.date_filter},
    )
    emit_json_or_summary(data, args.json, "orders")


def cmd_order(args: argparse.Namespace) -> None:
    order_id = urllib.parse.quote(args.order_id, safe="")
    data = account_api("GET", f"/shoppers/my/past-orders/{order_id}")
    emit_json_or_summary(data, args.json, "order")


def cmd_order_items(args: argparse.Namespace) -> None:
    order_id = urllib.parse.quote(args.order_id, safe="")
    suffix = "/items" if args.order_id == "all" else f"/{order_id}/items"
    data = account_api(
        "GET",
        f"/shoppers/my/past-orders{suffix}",
        params={"page": args.page, "size": args.limit, "sort": args.sort},
    )
    emit_json_or_summary(data, args.json, "order items")


def fetch_past_order_items(order_id: str, *, page_size: int = 100) -> Any:
    """Fetch every catalogue page for one past order (the API caps size at 100)."""
    payload = account_api(
        "GET",
        f"/shoppers/my/past-orders/{order_id}/items",
        params={"page": 1, "size": page_size},
    )
    if not isinstance(payload, dict) or not isinstance(payload.get("products"), dict):
        return payload
    first_products = payload["products"]
    items = list(first_products.get("items") or [])
    try:
        total = int(first_products.get("totalItems") or len(items))
    except (TypeError, ValueError):
        total = len(items)

    page = 1
    while len(items) < total and page < 50:
        page += 1
        next_payload = account_api(
            "GET",
            f"/shoppers/my/past-orders/{order_id}/items",
            params={"page": page, "size": page_size},
        )
        next_products = (
            next_payload.get("products")
            if isinstance(next_payload, dict)
            and isinstance(next_payload.get("products"), dict)
            else {}
        )
        next_items = next_products.get("items")
        if not isinstance(next_items, list) or not next_items:
            break
        items.extend(next_items)

    combined = dict(payload)
    combined_products = dict(first_products)
    combined_products["items"] = items
    combined_products["totalItems"] = total
    combined["products"] = combined_products
    return combined


def cmd_invoice_items(args: argparse.Namespace) -> None:
    order_id = urllib.parse.quote(args.order_id, safe="")
    try:
        from invoice_parser import (
            InvoiceParseError,
            combine_parsed_invoice_with_order_items,
            parse_invoice_pdf,
            validate_invoice_order_number,
        )
    except ImportError:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        from invoice_parser import (
            InvoiceParseError,
            combine_parsed_invoice_with_order_items,
            parse_invoice_pdf,
            validate_invoice_order_number,
        )

    try:
        invoice = parse_invoice_pdf(args.invoice_pdf)
        validate_invoice_order_number(invoice.get("order_number"), args.order_id)
        payload = fetch_past_order_items(order_id)
        data = combine_parsed_invoice_with_order_items(
            invoice,
            payload,
            min_confidence=args.min_confidence,
        )
    except InvoiceParseError as exc:
        die(str(exc), 2)

    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
        return
    summary = data["summary"]
    print(
        f"{summary['matched']}/{summary['invoice_items']} invoice item(s) matched "
        f"to {summary['order_products']} past-order product(s)"
    )
    print(
        f"Unmatched invoice items: {summary['unmatched_invoice_items']}; "
        f"ambiguous matches: {summary['ambiguous']}"
    )
    for item in data["items"]:
        sku = item.get("sku") or "UNMATCHED"
        confidence_label = f"{float(item.get('match_confidence') or 0):.1%}"
        warning = " ambiguous" if item.get("match_ambiguous") else ""
        print(
            f"  ref {item['ref']:>3}  {sku:<10}  {confidence_label}{warning}  "
            f"{item['invoice_description']}"
        )


def cmd_favourites(args: argparse.Namespace) -> None:
    data = account_api(
        "GET",
        "/shoppers/my/favourites",
        params={
            "page": args.page,
            "size": args.limit,
            "sort": args.sort,
        },
    )
    emit_json_or_summary(data, args.json, "favourites")


def cmd_lists(args: argparse.Namespace) -> None:
    data = account_api("GET", "/shoppers/my/saved-lists")
    emit_json_or_summary(data, args.json, "saved lists")


def cmd_list_detail(args: argparse.Namespace) -> None:
    list_id = urllib.parse.quote(args.list_id, safe="")
    data = account_api(
        "GET",
        f"/shoppers/my/saved-lists/{list_id}/items",
        params={"page": args.page, "size": args.limit, "sort": args.sort},
    )
    emit_json_or_summary(data, args.json, "list items")


LIST_CREATE_SOURCES = {
    # Woolworths' current UI/API does not expose a standalone empty-list
    # source. Saving an empty trolley is the supported way to create one.
    "empty": "Trolley",
    "trolley": "Trolley",
    "favourites": "FavouritesAllItems",
    "list": "MySavedList",
    "order": "PastOrders",
    "all-orders": "PastOrdersMasterAllItems",
}


def list_create_payload(args: argparse.Namespace) -> dict[str, Any]:
    body: dict[str, Any] = {
        "listName": args.name,
        "addFromListSource": LIST_CREATE_SOURCES[args.source],
    }
    if args.source_id:
        body["sourceListId"] = args.source_id
    if args.source in {"list", "order"} and not args.source_id:
        die(f"list-create --source {args.source} requires --source-id", 2)
    return body


def cmd_list_create(args: argparse.Namespace) -> None:
    if args.source == "empty":
        trolley = read_cart()
        if trolley.get("items"):
            die(
                "empty list creation requires an empty trolley; remove its items "
                "first or explicitly use --source trolley to copy them",
                2,
            )
    data = account_api("POST", "/shoppers/my/saved-lists", list_create_payload(args))
    emit_json_or_summary(data, args.json, "list created")


def cmd_list_delete(args: argparse.Namespace) -> None:
    if not args.yes:
        die("list-delete is destructive; repeat with --yes to confirm", 2)
    list_id = urllib.parse.quote(args.list_id, safe="")
    data = account_api("DELETE", f"/shoppers/my/saved-lists/{list_id}")
    emit_json_or_summary(data, args.json, "list deleted")


def list_item_payload(args: argparse.Namespace) -> dict[str, Any]:
    return {"itemsToAdd": [{"sku": str(args.sku), "quantity": args.quantity}]}


def write_list_item(args: argparse.Namespace, summary: str) -> None:
    list_id = urllib.parse.quote(args.list_id, safe="")
    sku = urllib.parse.quote(args.sku, safe="")
    data = account_api(
        "POST",
        f"/shoppers/my/saved-lists/{list_id}/items/{sku}",
        list_item_payload(args),
    )
    emit_json_or_summary(data, args.json, summary)


def cmd_list_add(args: argparse.Namespace) -> None:
    write_list_item(args, "list item added")


def cmd_list_update(args: argparse.Namespace) -> None:
    write_list_item(args, "list item quantity updated")


def cmd_list_remove(args: argparse.Namespace) -> None:
    if not args.yes:
        die("list-remove is destructive; repeat with --yes to confirm", 2)
    list_id = urllib.parse.quote(args.list_id, safe="")
    sku = urllib.parse.quote(args.sku, safe="")
    data = account_api("DELETE", f"/shoppers/my/saved-lists/{list_id}/items/{sku}")
    emit_json_or_summary(data, args.json, "list item removed")


def cart_products(data: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            if value.get("sku") and (
                "quantity" in value
                or "quantityInTrolley" in value
                or isinstance(value.get("item"), dict)
            ):
                found.append(value)
            for nested_value in value.values():
                walk(nested_value)
        elif isinstance(value, list):
            for nested_value in value:
                walk(nested_value)

    walk(data)
    unique: dict[str, dict[str, Any]] = {}
    for item in found:
        unique.setdefault(str(item.get("sku")), item)
    return list(unique.values())


def cart_item_quantity(item: dict[str, Any]) -> float:
    value = first_value(item, "quantity", "quantityInTrolley", "purchasingQuantity")
    if isinstance(value, dict):
        value = first_value(value, "value", "quantity")
    try:
        quantity = float(value or 0)
        return quantity if math.isfinite(quantity) else 0
    except (TypeError, ValueError):
        return 0


def cart_payload(identifier: str, quantity: int | float, unit: str) -> dict[str, Any]:
    try:
        numeric_quantity = float(quantity)
    except (TypeError, ValueError):
        die("trolley quantity must be numeric", 2)
    if not math.isfinite(numeric_quantity) or numeric_quantity < 0:
        die("trolley quantity must be finite and non-negative", 2)
    if unit == "Each" and numeric_quantity != int(numeric_quantity):
        die("Each quantities must be whole numbers; use --unit Kg for a weight", 2)
    value: int | float = (
        int(numeric_quantity) if numeric_quantity.is_integer() else numeric_quantity
    )
    return graphql_api.cart_quantity_request(str(identifier), value)


def read_cart() -> dict[str, Any]:
    payload = account_graphql(graphql_api.customer_cart_request())
    return parse_graphql(graphql_api.parse_customer_cart, payload)


def unit_family(value: Any) -> str | None:
    normalized = str(value or "").strip().lower().replace(" ", "")
    if normalized in {"ea", "each", "quantity"}:
        return "each"
    if normalized in {"kg", "kilogram", "kilograms", "weight"}:
        return "kg"
    return normalized or None


def choose_variant_key(
    options: list[dict[str, Any]], *, requested_unit: str | None, identifier: str
) -> str:
    requested_family = unit_family(requested_unit)
    candidates = options
    if requested_family:
        candidates = [
            option
            for option in options
            if unit_family(option.get("unit")) == requested_family
        ]
    keys = {
        str(option.get("variant_key"))
        for option in candidates
        if option.get("variant_key")
    }
    if len(keys) == 1:
        return keys.pop()
    if not keys and requested_family:
        die(f"product {identifier} has no {requested_unit} purchasing variant")
    die(
        f"product {identifier} has multiple purchasing variants; pass the exact "
        "variant key"
    )
    raise AssertionError("unreachable")


def trolley_variant_key(
    options: list[dict[str, Any]], requested_unit: str | None
) -> str | None:
    family = unit_family(requested_unit)
    candidates = options
    if family:
        candidates = [
            item for item in options if unit_family(item.get("unit")) == family
        ]
    keys = {str(item["variant_key"]) for item in candidates if item.get("variant_key")}
    return keys.pop() if len(keys) == 1 else None


def resolve_variant_key(
    identifier: str, cart: dict[str, Any], unit: str | None = None
) -> str:
    value = str(identifier).strip()
    items = [item for item in cart.get("items") or [] if isinstance(item, dict)]
    exact = [item for item in items if str(item.get("variant_key") or "") == value]
    if exact:
        return value
    trolley_options = [item for item in items if str(item.get("sku") or "") == value]
    if trolley_options:
        existing_key = trolley_variant_key(trolley_options, unit)
        if existing_key:
            return existing_key
    if "-" in value:
        return value
    payload = graphql_json(graphql_api.product_detail_request(value))
    product = parse_graphql(graphql_api.parse_product_detail, payload)
    return choose_variant_key(
        product.get("variants") or [], requested_unit=unit, identifier=value
    )


def emit_cart(cart: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(cart, indent=2, ensure_ascii=False, allow_nan=False))
        return
    print(
        f"{cart.get('unique_products', 0)} trolley product(s); "
        f"{cart.get('item_count', 0)} item(s)"
    )
    for item in cart.get("items") or []:
        print(
            f"  {item.get('sku')}  {item.get('name') or ''}  "
            f"qty {item.get('quantity')}  {money(item.get('line_total'))}"
        )
    if cart.get("order_subtotal") is not None:
        print(f"Order subtotal: {money(cart['order_subtotal'])}")


def cmd_cart(args: argparse.Namespace) -> None:
    emit_cart(read_cart(), args.json)


def cmd_cart_add(args: argparse.Namespace) -> None:
    current = read_cart()
    variant_key = resolve_variant_key(args.sku, current, args.unit)
    existing = 0.0
    for item in current.get("items") or []:
        if str(item.get("variant_key")) == variant_key:
            existing = float(item.get("quantity") or 0)
            break
    target = existing + float(args.quantity)
    request = cart_payload(variant_key, target, args.unit)
    payload = account_graphql(request, mutation=True)
    cart = parse_graphql(
        graphql_api.parse_customer_cart,
        payload,
        mutation_field="setCartLineItemQuantity",
    )
    emit_cart(cart, args.json)


def cmd_cart_update(args: argparse.Namespace) -> None:
    current = read_cart()
    variant_key = resolve_variant_key(args.sku, current, args.unit)
    request = cart_payload(variant_key, args.quantity, args.unit)
    payload = account_graphql(request, mutation=True)
    cart = parse_graphql(
        graphql_api.parse_customer_cart,
        payload,
        mutation_field="setCartLineItemQuantity",
    )
    emit_cart(cart, args.json)


def cmd_cart_remove(args: argparse.Namespace) -> None:
    if not args.yes:
        die("cart-remove is destructive; repeat with --yes to confirm", 2)
    current = read_cart()
    variant_key = resolve_variant_key(args.sku, current, args.unit)
    payload = account_graphql(
        graphql_api.cart_quantity_request(variant_key, 0),
        mutation=True,
    )
    cart = parse_graphql(
        graphql_api.parse_customer_cart,
        payload,
        mutation_field="setCartLineItemQuantity",
    )
    emit_cart(cart, args.json)


def cmd_cart_clear(args: argparse.Namespace) -> None:
    if not args.yes:
        die("cart-clear is destructive; repeat with --yes to confirm", 2)
    payload = account_graphql(graphql_api.clear_cart_request(), mutation=True)
    cart = parse_graphql(
        graphql_api.parse_customer_cart,
        payload,
        mutation_field="clearCart",
    )
    emit_cart(cart, args.json)


def build_parser(include_account: bool | None = None) -> argparse.ArgumentParser:
    if include_account is None:
        include_account = account_commands_enabled()
    description = (
        "Woolworths NZ product lookup, personal orders, saved lists, and trolley CLI."
        if include_account
        else "Lightweight Woolworths NZ product lookup CLI (public endpoints; no login required)."
    )
    ap = argparse.ArgumentParser(description=description)
    sub = ap.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("search", help="search products")
    sp.add_argument("query")
    sp.add_argument("--limit", type=positive_int, default=10)
    sp.add_argument("--page", type=positive_int, default=1)
    sp.add_argument("--size", help="filter returned products by size text, e.g. 2L")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_search)

    sp = sub.add_parser("specials", help="list specials, optionally filtered by query")
    sp.add_argument("query", nargs="?")
    sp.add_argument("--limit", type=positive_int, default=10)
    sp.add_argument("--page", type=positive_int, default=1)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_specials)

    sp = sub.add_parser("browse", help="browse a Woolworths category key")
    sp.add_argument(
        "category_id", help="category key returned by the categories command"
    )
    sp.add_argument("--limit", type=positive_int, default=10)
    sp.add_argument("--page", type=positive_int, default=1)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_browse)

    sp = sub.add_parser("categories", help="list Woolworths product categories")
    sp.add_argument("category_key", nargs="?", help="optional parent category key")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_categories)

    sp = sub.add_parser("product", help="fetch one or more product SKUs")
    sp.add_argument("skus", nargs="+")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_product)

    if not include_account:
        return ap

    sp = sub.add_parser("auth", help="manage the local Woolworths browser session")
    auth_sub = sp.add_subparsers(dest="auth_command", required=True)
    auth_login = auth_sub.add_parser(
        "login", help="sign in and cache a reusable browser session"
    )
    auth_login.add_argument(
        "--headed", action="store_true", help="show the login browser"
    )
    auth_login.set_defaults(func=cmd_auth_login)
    auth_status = auth_sub.add_parser("status", help="validate the cached session")
    auth_status.add_argument("--json", action="store_true")
    auth_status.set_defaults(func=cmd_auth_status)
    auth_logout = auth_sub.add_parser(
        "logout", help="remove only the local session cache"
    )
    auth_logout.set_defaults(func=cmd_auth_logout)

    sp = sub.add_parser("orders", help="list personal past orders")
    sp.add_argument("--page", type=positive_int, default=1)
    sp.add_argument("--date-filter", help="server date filter, e.g. 180")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_orders)

    sp = sub.add_parser("order", help="fetch one personal past order")
    sp.add_argument("order_id")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_order)

    sp = sub.add_parser(
        "order-items", help="list items from a past order, or all past orders"
    )
    sp.add_argument("order_id", help="order id or 'all'")
    sp.add_argument("--page", type=positive_int, default=1)
    sp.add_argument("--limit", type=positive_int, default=48)
    sp.add_argument("--sort")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_order_items)

    sp = sub.add_parser(
        "invoice-items",
        help="join a tax-invoice PDF to past-order products and SKUs",
    )
    sp.add_argument("order_id", help="order id for the invoice")
    sp.add_argument("invoice_pdf", help="local Woolworths tax-invoice PDF")
    sp.add_argument(
        "--min-confidence",
        type=confidence,
        default=0.72,
        help="minimum name-match confidence from 0 to 1 (default: 0.72)",
    )
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_invoice_items)

    sp = sub.add_parser("favourites", help="list personal Woolworths favourites")
    sp.add_argument("--page", type=positive_int, default=1)
    sp.add_argument("--limit", type=positive_int, default=48)
    sp.add_argument("--sort")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_favourites)

    sp = sub.add_parser("lists", help="list personal saved lists")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_lists)

    sp = sub.add_parser("list", help="read the products in one saved list")
    sp.add_argument("list_id")
    sp.add_argument("--page", type=positive_int, default=1)
    sp.add_argument("--limit", type=positive_int, default=48)
    sp.add_argument("--sort")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_list_detail)

    sp = sub.add_parser("list-create", help="create a personal saved list")
    sp.add_argument("name", type=nonempty_name)
    sp.add_argument("--source", choices=sorted(LIST_CREATE_SOURCES), default="empty")
    sp.add_argument(
        "--source-id", help="existing list or order id for the selected source"
    )
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_list_create)

    sp = sub.add_parser("list-delete", help="permanently delete a personal saved list")
    sp.add_argument("list_id")
    sp.add_argument("--yes", action="store_true", help="confirm permanent deletion")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_list_delete)

    for command, help_text, handler, qty_required in (
        ("list-add", "add a product to a personal saved list", cmd_list_add, False),
        ("list-update", "set a saved-list product quantity", cmd_list_update, True),
    ):
        sp = sub.add_parser(command, help=help_text)
        sp.add_argument("list_id")
        sp.add_argument("sku")
        if qty_required:
            sp.add_argument("--quantity", type=positive_quantity, required=True)
        else:
            sp.add_argument("--quantity", type=positive_quantity, default=1)
        sp.add_argument("--json", action="store_true")
        sp.set_defaults(func=handler)

    sp = sub.add_parser(
        "list-remove", help="remove a product from a personal saved list"
    )
    sp.add_argument("list_id")
    sp.add_argument("sku")
    sp.add_argument("--yes", action="store_true", help="confirm item removal")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_list_remove)

    sp = sub.add_parser("cart", help="show the current personal trolley")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_cart)

    for command, help_text, func, qty_required in (
        ("cart-add", "increment a product quantity in the trolley", cmd_cart_add, False),
        ("cart-update", "set a product quantity in the trolley", cmd_cart_update, True),
    ):
        sp = sub.add_parser(command, help=help_text)
        sp.add_argument("sku")
        if qty_required:
            sp.add_argument("--quantity", type=positive_quantity, required=True)
        else:
            sp.add_argument("--quantity", type=positive_quantity, default=1)
        sp.add_argument("--unit", choices=("Each", "Kg"), default="Each")
        sp.add_argument("--json", action="store_true")
        sp.set_defaults(func=func)

    sp = sub.add_parser("cart-remove", help="remove a product from the trolley")
    sp.add_argument("sku")
    sp.add_argument("--unit", choices=("Each", "Kg"), default="Each")
    sp.add_argument("--yes", action="store_true", help="confirm item removal")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_cart_remove)

    sp = sub.add_parser("cart-clear", help="remove every product from the trolley")
    sp.add_argument("--yes", action="store_true", help="confirm clearing the trolley")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_cart_clear)
    return ap


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
