#!/usr/bin/env python3
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).parent.parent
CLI = SKILL_DIR / "scripts" / "cli.py"


def run(args: list) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CLI)] + args,
        capture_output=True,
        text=True,
        cwd=str(SKILL_DIR),
        timeout=45,
    )


def test(name: str, fn):
    try:
        ok = fn()
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}")
        return ok
    except Exception as e:
        print(f"[FAIL] {name}")
        print(f"  error: {e}")
        return False


results = []


def load_cli():
    import importlib.util

    name = f"woolworths_nz_cli_{len(sys.modules)}"
    spec = importlib.util.spec_from_file_location(name, CLI)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_product_fixture():
    module = load_cli()
    record = module.parse_product(
        {
            "sku": "705692",
            "name": "Synthetic Milk",
            "brand": "Example",
            "slug": "synthetic-milk",
            "price": {
                "originalPrice": 4.5,
                "salePrice": 3.9,
                "isSpecial": True,
                "savePrice": 0.6,
            },
            "size": {"volumeSize": "2L", "cupPrice": 0.20, "cupMeasure": "100ml"},
            "breadcrumb": {"department": {"name": "Fresh"}, "aisle": {"name": "Dairy"}},
        }
    )
    assert record["sku"] == "705692"
    assert record["sale_price"] == 3.9
    assert record["is_special"] is True
    assert record["category"] == "Fresh / Dairy"
    print("[PASS] fixture Woolworths product normalisation")
    return True


results.append(test("fixture product parser", test_product_fixture))


def load_graphql_api():
    import importlib.util

    path = SKILL_DIR / "scripts" / "graphql_api.py"
    name = f"woolworths_nz_graphql_{len(sys.modules)}"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_graphql_product_contract():
    module = load_graphql_api()
    fixture = json.loads(
        (SKILL_DIR / "tests" / "fixtures" / "graphql-products.json").read_text()
    )
    request = module.product_search_request(
        mode="keyword", value="milk", page=1, limit=24
    )
    assert request["operationName"] == "ProductSearch"
    assert request["variables"]["searchInput"]["byKeyword"]["pageIndex"] == 0
    parsed = module.parse_product_search(fixture)
    assert parsed["count"] == 1
    assert parsed["total"] == 1
    assert parsed["products"][0]["sku"] == "705692"
    assert parsed["products"][0]["variant_key"] == "705692-EA"
    assert parsed["products"][0]["sale_price"] == 3.9
    assert parsed["products"][0]["category"] == "Fresh / Dairy / Milk"
    return True


results.append(
    test("GraphQL product request and parser", test_graphql_product_contract)
)


def test_specials_overfetch_before_filter():
    cli = load_cli()
    requests = []
    emitted = []
    products = [
        {"sku": f"regular-{index}", "is_special": False} for index in range(3)
    ] + [{"sku": f"special-{index}", "is_special": True} for index in range(3)]
    cli.graphql_json = lambda request: requests.append(request) or {}
    cli.parse_graphql = lambda *_args, **_kwargs: {
        "products": products,
        "total": 6,
        "page": 1,
        "page_size": 24,
        "total_pages": 1,
    }
    cli.emit = lambda data, _as_json: emitted.append(data)
    args = cli.argparse.Namespace(query="cheese", page=1, limit=3, json=True)
    cli.cmd_specials(args)
    search_input = requests[0]["variables"]["searchInput"]["byKeyword"]
    assert search_input["pageSize"] > args.limit
    assert emitted[0]["count"] == 3
    assert all(item["is_special"] for item in emitted[0]["products"])
    return True


results.append(
    test("specials overfetch before filtering", test_specials_overfetch_before_filter)
)


def test_trolley_unit_resolution():
    graph = load_graphql_api()
    cli = load_cli()
    detail_request = graph.product_detail_request("424242")
    assert (
        "... on GroceryVariant {\n          key sku richDescription name"
        in detail_request["query"]
    )
    fixture = json.loads(
        (SKILL_DIR / "tests" / "fixtures" / "graphql-product-detail.json").read_text()
    )
    product = graph.parse_product_detail(fixture)
    assert product["variants"] == [
        {
            "variant_key": "424242-EA",
            "variant_sku": "424242-EA",
            "unit": "EA",
            "name": "Synthetic Produce Each",
        },
        {
            "variant_key": "424242-KG",
            "variant_sku": "424242-KG",
            "unit": "KG",
            "name": "Synthetic Produce By Weight",
        },
    ]
    detail_requests = []

    def fixture_detail(request):
        detail_requests.append(request)
        return fixture

    cli.graphql_json = fixture_detail
    empty = {"items": []}
    assert cli.resolve_variant_key("424242", empty, "Each") == "424242-EA"
    assert cli.resolve_variant_key("424242", empty, "Kg") == "424242-KG"
    existing_each = {
        "items": [
            {
                "sku": "424242",
                "variant_key": "424242-EA",
                "unit": "EA",
            }
        ]
    }
    assert cli.resolve_variant_key("424242", existing_each, "Kg") == "424242-KG"
    ambiguous = {
        "items": [
            {"sku": "424242", "variant_key": "424242-EA", "unit": "EA"},
            {"sku": "424242", "variant_key": "424242-KG", "unit": "KG"},
        ]
    }
    try:
        cli.resolve_variant_key("424242", ambiguous)
    except SystemExit:
        pass
    else:
        raise AssertionError("ambiguous trolley SKU must require an exact variant key")
    return True


results.append(
    test("trolley unit resolves exact variant", test_trolley_unit_resolution)
)


def test_graphql_cart_contract():
    module = load_graphql_api()
    cart_request = module.customer_cart_request()
    assert "product {\n        name\n        slug" in cart_request["query"]
    fixture = json.loads(
        (SKILL_DIR / "tests" / "fixtures" / "graphql-cart.json").read_text()
    )
    parsed = module.parse_customer_cart(fixture)
    assert parsed["cart_key"] == "synthetic-cart"
    assert parsed["item_count"] == 2
    assert parsed["items"][0]["variant_key"] == "705692-EA"
    assert parsed["items"][0]["unit"] == "EA"
    assert parsed["items"][0]["quantity"] == 2
    update = module.cart_quantity_request("705692-EA", 3)
    assert update["operationName"] == "SetCartLineItemQuantity"
    assert update["variables"]["input"]["cartLineItemQuantityUpdates"] == [
        {"variantKey": "705692-EA", "quantity": 3}
    ]
    clear = module.clear_cart_request()
    assert clear["operationName"] == "ClearCart"
    return True


results.append(test("GraphQL trolley request and parser", test_graphql_cart_contract))


def test_graphql_errors_fail_closed():
    module = load_graphql_api()
    try:
        module.parse_customer_cart(
            {"data": {"customerCart": {}}, "errors": [{"message": "fixture error"}]}
        )
    except module.GraphQLContractError as exc:
        assert "fixture error" in str(exc)
    else:
        raise AssertionError("GraphQL errors must fail closed")
    return True


results.append(test("GraphQL errors fail closed", test_graphql_errors_fail_closed))


def test_account_command_gating():
    module = load_cli()
    public_help = module.build_parser(include_account=False).format_help()
    account_help = module.build_parser(include_account=True).format_help()
    assert "cart-add" not in public_help and "invoice-items" not in public_help
    assert "cart-add" in account_help and "invoice-items" in account_help
    assert module.account_commands_enabled({}) is False
    assert (
        module.account_commands_enabled(
            {
                "WOOLWORTHS_EMAIL": "fixture@example.test",
                "WOOLWORTHS_PASSWORD": "fixture",
            }
        )
        is True
    )
    return True


results.append(
    test("account commands are credential-gated", test_account_command_gating)
)


def test_session_cache_is_bound_to_account():
    module = load_cli()
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "cookies.json"
        module.session_file = lambda: path
        matching_env = {
            "WOOLWORTHS_EMAIL": "first.fixture@example.test",
            "WOOLWORTHS_PASSWORD": "fixture",
        }
        with mock.patch.dict(os.environ, matching_env, clear=False):
            account_hash = module.account_cache_key()
            path.write_text(
                json.dumps(
                    {
                        "schema_version": "1",
                        "account_hash": account_hash,
                        "cookies": [
                            {
                                "name": "session",
                                "value": "fixture",
                                "domain": ".woolworths.co.nz",
                            }
                        ],
                    }
                )
            )
            assert len(module.load_session_cookies()) == 1
            with mock.patch.dict(
                os.environ,
                {"WOOLWORTHS_EMAIL": "second.fixture@example.test"},
                clear=False,
            ):
                assert module.load_session_cookies() == []

            # Legacy unbound list caches are intentionally invalidated.
            path.write_text(
                json.dumps(
                    [
                        {
                            "name": "session",
                            "value": "fixture",
                            "domain": ".woolworths.co.nz",
                        }
                    ]
                )
            )
            assert module.load_session_cookies() == []
    return True


results.append(
    test(
        "session cache is bound to supplied account",
        test_session_cache_is_bound_to_account,
    )
)


def test_cookie_cache_is_created_private():
    module = load_cli()
    sys.path.insert(0, str(CLI.parent))
    import browser_auth

    with tempfile.TemporaryDirectory() as directory:
        parent = Path(directory) / "woolworths-nz"
        path = parent / "cookies.json"
        browser_auth._save_cookies(
            path,
            [
                {
                    "name": "session",
                    "value": "fixture",
                    "domain": ".woolworths.co.nz",
                }
            ],
            "fixture@example.test",
        )
        payload = json.loads(path.read_text())
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert stat.S_IMODE(parent.stat().st_mode) == 0o700
        assert payload["account_hash"] == module.account_cache_key(
            "fixture@example.test"
        )
        assert "fixture@example.test" not in path.read_text()
        assert not list(parent.glob("*.tmp"))
    return True


results.append(
    test("cookie cache is atomically private", test_cookie_cache_is_created_private)
)


def test_custom_cache_parent_permissions_are_preserved():
    sys.path.insert(0, str(CLI.parent))
    import browser_auth

    with tempfile.TemporaryDirectory() as directory:
        parent = Path(directory) / "woolworths-nz"
        parent.mkdir(mode=0o755)
        parent.chmod(0o755)
        path = parent / "cookies.json"
        browser_auth._save_cookies(
            path,
            [
                {
                    "name": "session",
                    "value": "fixture",
                    "domain": ".woolworths.co.nz",
                }
            ],
            "fixture@example.test",
        )
        assert stat.S_IMODE(parent.stat().st_mode) == 0o755
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    return True


results.append(
    test(
        "custom cache parent permissions are preserved",
        test_custom_cache_parent_permissions_are_preserved,
    )
)


def test_response_cookie_merge_is_domain_scoped():
    module = load_cli()

    class FakeHeaders:
        def get_all(self, name):
            if name.lower() != "set-cookie":
                return []
            return [
                "ak_bmsc=fresh; Domain=.woolworths.co.nz; Path=/; Secure; HttpOnly",
                "foreign=blocked; Domain=.example.test; Path=/; Secure",
            ]

    original = [
        {
            "name": "ak_bmsc",
            "value": "stale",
            "domain": ".woolworths.co.nz",
            "path": "/",
        },
        {
            "name": "session",
            "value": "fixture",
            "domain": ".woolworths.co.nz",
            "path": "/",
        },
    ]
    merged, changed = module.merge_response_cookies(original, FakeHeaders())
    by_name = {item["name"]: item for item in merged}
    assert changed is True
    assert by_name["ak_bmsc"]["value"] == "fresh"
    assert by_name["session"]["value"] == "fixture"
    assert "foreign" not in by_name
    assert original[0]["value"] == "stale"
    return True


results.append(
    test(
        "response cookie refresh stays domain-scoped",
        test_response_cookie_merge_is_domain_scoped,
    )
)


def test_account_request_contract():
    module = load_cli()
    captured = {"requests": [], "saved": []}

    class FakeResponse:
        def __init__(self, payload, headers=None):
            self.payload = payload
            self.headers = headers

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps(self.payload).encode()

    class FakeHeaders:
        def __init__(self, values):
            self.values = values

        def get_all(self, name):
            return self.values if name.lower() == "set-cookie" else []

    module.ensure_account_session = lambda **_kwargs: [
        {
            "name": "XSRF-TOKEN",
            "value": "fixture%20token",
            "domain": ".woolworths.co.nz",
        },
        {"name": "session", "value": "fixture", "domain": ".woolworths.co.nz"},
        {"name": "ak_bmsc", "value": "stale", "domain": ".woolworths.co.nz"},
    ]
    module.save_session_cookies = lambda cookies: captured["saved"].append(cookies)

    def fake_urlopen(request, timeout):
        captured["requests"].append((request, timeout))
        if request.method == "GET":
            return FakeResponse(
                {"isAuthenticated": True},
                FakeHeaders(
                    [
                        "ak_bmsc=fresh; Domain=.woolworths.co.nz; "
                        "Path=/; Secure; HttpOnly"
                    ]
                ),
            )
        return FakeResponse({"ok": True})

    module.urllib.request.urlopen = fake_urlopen
    result = module.account_api(
        "POST",
        "/trolleys/my/items",
        {"sku": "705692", "quantity": 2, "pricingUnit": "Each"},
    )
    assert len(captured["requests"]) == 2
    refresh_request = captured["requests"][0][0]
    request = captured["requests"][1][0]
    headers = {key.lower(): value for key, value in request.header_items()}
    assert result == {"ok": True}
    assert refresh_request.method == "GET"
    assert (
        refresh_request.full_url == "https://www.woolworths.co.nz/api/v1/bff/get-user"
    )
    assert request.method == "POST"
    assert request.full_url == "https://www.woolworths.co.nz/api/v1/trolleys/my/items"
    assert headers["x-xsrf-token"] == "fixture token"
    assert headers["x-requested-with"] == "OnlineShopping.WebApp"
    assert headers["cache-control"] == "no-cache"
    assert "ak_bmsc=fresh" in headers["cookie"]
    assert "ak_bmsc=stale" not in headers["cookie"]
    assert captured["saved"]
    assert json.loads(request.data) == {
        "sku": "705692",
        "quantity": 2,
        "pricingUnit": "Each",
    }
    return True


results.append(
    test("authenticated request headers and payload", test_account_request_contract)
)


def test_account_graphql_contract():
    module = load_cli()
    graph = load_graphql_api()
    captured = []
    cookies = [
        {"name": "XSRF-TOKEN", "value": "fixture-token", "domain": ".woolworths.co.nz"},
        {"name": "session", "value": "fixture", "domain": ".woolworths.co.nz"},
    ]

    class FakeResponse:
        headers = None

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"data":{"customerCart":{"lineItems":[]}}}'

    module.ensure_account_session = lambda **_kwargs: cookies
    module.refresh_account_cookies = lambda value, **_kwargs: value
    module.update_session_from_response = lambda *_args, **_kwargs: None

    def fake_urlopen(request, timeout):
        captured.append((request, timeout))
        return FakeResponse()

    module.urllib.request.urlopen = fake_urlopen
    module.account_graphql(graph.customer_cart_request())
    module.account_graphql(graph.cart_quantity_request("705692-EA", 2), mutation=True)
    assert len(captured) == 2
    assert captured[0][0].get_header("Wnzx-operation-name") == "CustomerCart"
    assert captured[1][0].get_header("Wnzx-operation-name") == "SetCartLineItemQuantity"
    assert captured[1][0].get_header("X-xsrf-token") == "fixture-token"
    request_payload = json.loads(captured[1][0].data)
    assert request_payload["variables"]["input"]["cartLineItemQuantityUpdates"] == [
        {"variantKey": "705692-EA", "quantity": 2}
    ]
    try:
        module.account_graphql(
            {"operationName": "PlaceOrder", "query": "mutation PlaceOrder { x }"},
            mutation=True,
        )
    except SystemExit:
        pass
    else:
        raise AssertionError("unapproved account mutations must be blocked")
    return True


results.append(test("current GraphQL trolley transport", test_account_graphql_contract))


def test_account_graphql_refresh_retry():
    module = load_cli()
    graph = load_graphql_api()
    cookies = [
        {
            "name": "XSRF-TOKEN",
            "value": "fixture-token",
            "domain": ".woolworths.co.nz",
        }
    ]
    session_calls = []
    request_calls = []

    def fake_session(**kwargs):
        session_calls.append(kwargs)
        return cookies

    class FakeResponse:
        headers = None

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"data":{"setCartLineItemQuantity":{"lineItems":[]}}}'

    def fake_urlopen(request, timeout):
        request_calls.append((request, timeout))
        if len(request_calls) == 1:
            raise module.urllib.error.HTTPError(
                request.full_url, 401, "Unauthorized", {}, None
            )
        return FakeResponse()

    module.ensure_account_session = fake_session
    module.refresh_account_cookies = lambda value, **_kwargs: value
    module.update_session_from_response = lambda *_args, **_kwargs: None
    module.urllib.request.urlopen = fake_urlopen
    result = module.account_graphql(
        graph.cart_quantity_request("705692-EA", 2), mutation=True
    )
    assert result["data"]["setCartLineItemQuantity"]["lineItems"] == []
    assert len(request_calls) == 2
    assert sum(call.get("force") is True for call in session_calls) == 1
    return True


results.append(
    test("GraphQL 401 refreshes and retries once", test_account_graphql_refresh_retry)
)


def test_account_graphql_xsrf_refresh():
    module = load_cli()
    graph = load_graphql_api()
    state = {"fresh": False}
    requests = []
    stale = [{"name": "session", "value": "stale", "domain": ".woolworths.co.nz"}]
    fresh = [
        {
            "name": "XSRF-TOKEN",
            "value": "fresh-token",
            "domain": ".woolworths.co.nz",
        }
    ]

    def fake_session(**kwargs):
        if kwargs.get("force"):
            state["fresh"] = True
        return fresh if state["fresh"] else stale

    class FakeResponse:
        headers = None

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"data":{"clearCart":{"lineItems":[]}}}'

    def fake_urlopen(request, timeout):
        requests.append((request, timeout))
        return FakeResponse()

    module.ensure_account_session = fake_session
    module.refresh_account_cookies = lambda value, **_kwargs: value
    module.update_session_from_response = lambda *_args, **_kwargs: None
    module.urllib.request.urlopen = fake_urlopen
    module.account_graphql(graph.clear_cart_request(), mutation=True)
    assert len(requests) == 1
    assert requests[0][0].get_header("X-xsrf-token") == "fresh-token"
    return True


results.append(
    test(
        "GraphQL refreshes missing XSRF before send", test_account_graphql_xsrf_refresh
    )
)


def test_account_request_refresh_retry():
    module = load_cli()
    session_calls = []
    request_calls = []
    cookies = [
        {"name": "XSRF-TOKEN", "value": "fixture", "domain": ".woolworths.co.nz"},
        {"name": "session", "value": "fixture", "domain": ".woolworths.co.nz"},
    ]

    def fake_session(**kwargs):
        session_calls.append(kwargs)
        return cookies

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"ok":true}'

    def fake_urlopen(request, timeout):
        request_calls.append((request, timeout))
        if len(request_calls) == 1:
            raise module.urllib.error.HTTPError(
                request.full_url, 401, "expired", {}, None
            )
        return FakeResponse()

    module.ensure_account_session = fake_session
    module.urllib.request.urlopen = fake_urlopen
    assert module.account_api("GET", "/shoppers/my/saved-lists") == {"ok": True}
    assert len(request_calls) == 2
    assert any(call.get("force") is True for call in session_calls)
    return True


results.append(
    test("401 refreshes and retries once", test_account_request_refresh_retry)
)


def test_non_json_mutation_is_never_replayed():
    module = load_cli()
    request_calls = []
    session_calls = []
    cookies = [
        {"name": "XSRF-TOKEN", "value": "fixture", "domain": ".woolworths.co.nz"},
        {"name": "session", "value": "fixture", "domain": ".woolworths.co.nz"},
    ]

    def fake_session(**kwargs):
        session_calls.append(kwargs)
        return cookies

    class HtmlResponse:
        headers = None

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b"<html>uncertain response</html>"

    class AuthResponse:
        headers = None

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"isAuthenticated":true}'

    def fake_urlopen(request, timeout):
        request_calls.append((request, timeout))
        if request.method == "GET":
            return AuthResponse()
        return HtmlResponse()

    module.ensure_account_session = fake_session
    module.urllib.request.urlopen = fake_urlopen
    try:
        module.account_api(
            "POST",
            "/trolleys/my/items",
            {"sku": "705692", "quantity": 2, "pricingUnit": "Each"},
        )
    except SystemExit as exc:
        assert exc.code == 1
    else:
        raise AssertionError("non-JSON mutation should fail as uncertain")
    assert len(request_calls) == 2
    assert [request.method for request, _timeout in request_calls] == ["GET", "POST"]
    assert not any(call.get("force") is True for call in session_calls)
    return True


results.append(
    test(
        "non-JSON mutations are never replayed",
        test_non_json_mutation_is_never_replayed,
    )
)


def test_text_auth_status_rejects_anonymous_response():
    module = load_cli()
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "cookies.json"
        path.write_text("{}")
        module.session_file = lambda: path
        module.account_api = lambda *_args, **_kwargs: {
            "isAuthenticated": False,
            "isLoggedIn": False,
        }
        try:
            module.cmd_auth_status(module.argparse.Namespace(json=False))
        except SystemExit as exc:
            assert exc.code == 1
        else:
            raise AssertionError("anonymous status must not report a valid session")
    return True


results.append(
    test(
        "text auth status rejects anonymous response",
        test_text_auth_status_rejects_anonymous_response,
    )
)


def test_past_order_item_pagination():
    module = load_cli()
    calls = []

    def fake_account_api(method, path, data=None, *, params=None, retry_auth=True):
        calls.append((method, path, params))
        page = params["page"]
        items = (
            [{"sku": "111111"}, {"sku": "222222"}] if page == 1 else [{"sku": "333333"}]
        )
        return {"products": {"items": items, "totalItems": 3}}

    module.account_api = fake_account_api
    result = module.fetch_past_order_items("fixture-order", page_size=2)
    assert [item["sku"] for item in result["products"]["items"]] == [
        "111111",
        "222222",
        "333333",
    ]
    assert [call[2]["page"] for call in calls] == [1, 2]
    return True


results.append(
    test(
        "past-order items paginate for large invoices", test_past_order_item_pagination
    )
)


def test_list_and_cart_payloads():
    module = load_cli()
    parser = module.build_parser(include_account=True)
    assert (
        parser.parse_args(["list-add", "fixture-list", "705692"]).func
        is module.cmd_list_add
    )
    assert (
        parser.parse_args(
            ["list-update", "fixture-list", "705692", "--quantity", "3"]
        ).func
        is module.cmd_list_update
    )
    list_args = module.argparse.Namespace(sku="705692", quantity=3)
    assert module.list_item_payload(list_args) == {
        "itemsToAdd": [{"sku": "705692", "quantity": 3}]
    }
    calls = []
    module.account_api = lambda method, path, payload=None: (
        calls.append((method, path, payload)) or {"ok": True}
    )
    module.emit_json_or_summary = lambda *_args, **_kwargs: None
    module.cmd_list_update(
        module.argparse.Namespace(
            list_id="fixture-list", sku="705692", quantity=3, json=True
        )
    )
    assert calls == [
        (
            "POST",
            "/shoppers/my/saved-lists/fixture-list/items/705692",
            {"itemsToAdd": [{"sku": "705692", "quantity": 3}]},
        )
    ]
    trolley_request = module.cart_payload("705692-EA", 2, "Each")
    assert trolley_request["operationName"] == "SetCartLineItemQuantity"
    assert trolley_request["variables"]["input"] == {
        "cartLineItemQuantityUpdates": [{"variantKey": "705692-EA", "quantity": 2}]
    }
    cart = {
        "items": [
            {
                "products": [
                    {"sku": "705692", "name": "Fixture Milk", "quantity": {"value": 2}}
                ]
            }
        ]
    }
    products = module.cart_products(cart)
    assert len(products) == 1
    assert module.cart_item_quantity(products[0]) == 2

    create_payload = module.list_create_payload(
        module.argparse.Namespace(
            name="Fixture list",
            source="empty",
            source_id=None,
        )
    )
    assert create_payload == {
        "listName": "Fixture list",
        "addFromListSource": "Trolley",
    }
    calls = []

    def empty_trolley_account_api(method, path, data=None, **_kwargs):
        calls.append((method, path, data))
        return {"ok": True}

    module.read_cart = lambda: {"items": []}
    module.account_api = empty_trolley_account_api
    module.cmd_list_create(
        module.argparse.Namespace(
            name="Fixture list",
            source="empty",
            source_id=None,
            json=True,
        )
    )
    assert calls == [
        (
            "POST",
            "/shoppers/my/saved-lists",
            {"listName": "Fixture list", "addFromListSource": "Trolley"},
        ),
    ]

    module.read_cart = lambda: {
        "items": [{"sku": "705692", "variant_key": "705692-EA", "quantity": 1}]
    }
    try:
        module.cmd_list_create(
            module.argparse.Namespace(
                name="Fixture list",
                source="empty",
                source_id=None,
                json=True,
            )
        )
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("empty-list creation must refuse a non-empty trolley")
    try:
        module.positive_quantity("nan")
    except module.argparse.ArgumentTypeError:
        pass
    else:
        raise AssertionError("NaN must not be accepted as a quantity")
    try:
        module.cart_payload("705692", float("nan"), "Kg")
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("NaN must not reach a trolley payload")
    return True


results.append(
    test("saved-list and trolley payload contracts", test_list_and_cart_payloads)
)


def test_invoice_mismatch_fails_before_account_fetch():
    module = load_cli()
    sys.path.insert(0, str(CLI.parent))
    import invoice_parser

    events = []

    def fake_parse(_path):
        events.append("parse")
        return {"page_count": 1, "order_number": "invoice-order", "items": []}

    def fake_fetch(_order_id):
        events.append("fetch")
        return {"products": {"items": [], "totalItems": 0}}

    module.fetch_past_order_items = fake_fetch
    args = module.argparse.Namespace(
        order_id="different-order",
        invoice_pdf="fixture.pdf",
        min_confidence=0.72,
        json=True,
    )
    with mock.patch.object(invoice_parser, "parse_invoice_pdf", fake_parse):
        try:
            module.cmd_invoice_items(args)
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError("a mismatched invoice must be rejected")
    assert events == ["parse"]
    return True


results.append(
    test(
        "invoice mismatch fails before account fetch",
        test_invoice_mismatch_fails_before_account_fetch,
    )
)


def test_invoice_row_parser_and_sku_join():
    module = load_cli()
    sys.path.insert(0, str(CLI.parent))
    import invoice_parser

    def words(text, x0, top, fontname="Fixture-Regular"):
        result = []
        cursor = x0
        for token in text.split():
            width = max(4, len(token) * 4)
            result.append(
                {
                    "text": token,
                    "x0": cursor,
                    "x1": cursor + width,
                    "top": top,
                    "fontname": fontname,
                    "size": 9,
                }
            )
            cursor += width + 3
        return result

    boundaries = [0, 40, 300, 360, 420, 500, 580]
    fixture_words = []
    fixture_words += words(
        "Order Confirmation/Invoice Number fixture-order-123",
        370,
        2,
    )
    fixture_words += words("1", 10, 30)
    fixture_words += words("Fixture Tea Bags", 50, 30)
    fixture_words += words("2 ea", 310, 30)
    fixture_words += words("2 ea", 370, 30)
    fixture_words += words("$3.50/ea", 430, 30)
    fixture_words += words("$7.00", 510, 30)
    fixture_words += words("40 pack", 50, 42)
    fixture_words += words("2", 10, 60)
    fixture_words += words("Synthetic Biscuits 200 g", 50, 60)
    fixture_words += words("1 ea", 310, 60)
    fixture_words += words("1 ea", 370, 60)
    fixture_words += words("$4.20/ea", 430, 60)
    fixture_words += words("$4.20", 510, 60)

    rows = invoice_parser.parse_invoice_word_rows(
        fixture_words,
        boundaries,
        page_number=1,
        header_top=10,
    )
    assert len(rows) == 2
    assert rows[0]["invoice_description"] == "Fixture Tea Bags 40 pack"
    assert rows[0]["supplied_quantity"] == 2
    assert rows[1]["unit_price"] == 4.2
    invoice_order_number = invoice_parser.extract_invoice_order_number(fixture_words)
    assert invoice_order_number == "fixture-order-123"
    invoice_parser.validate_invoice_order_number(
        invoice_order_number,
        "FIXTUREORDER123",
    )
    try:
        invoice_parser.validate_invoice_order_number(
            invoice_order_number,
            "different-order",
        )
    except invoice_parser.InvoiceParseError:
        pass
    else:
        raise AssertionError("mismatched invoice/order identifiers must be rejected")

    products = [
        {
            "sku": "111111",
            "brand": "Example",
            "name": "Fixture Tea Bags",
            "variety": "",
            "size": {"volumeSize": "40 pack"},
        },
        {
            "sku": "222222",
            "brand": "Example",
            "name": "Synthetic Biscuits",
            "variety": "",
            "size": {"volumeSize": "200g"},
        },
    ]
    joined = invoice_parser.match_invoice_items(rows, products)
    assert joined["summary"]["matched"] == 2
    assert joined["summary"]["ambiguous"] == 0
    assert [item["sku"] for item in joined["items"]] == ["111111", "222222"]
    assert module.confidence("0.8") == 0.8
    return True


results.append(
    test(
        "invoice rows join deterministically to SKUs",
        test_invoice_row_parser_and_sku_join,
    )
)


def run_live(name: str, fn):
    try:
        outcome = fn()
    except subprocess.TimeoutExpired:
        print(f"[SKIP] live {name} (timed out)")
        return True
    except Exception as e:
        print(f"[FAIL] live {name}")
        print(f"  error: {e}")
        return False
    if outcome is True:
        print(f"[PASS] live {name}")
        return True
    if isinstance(outcome, str) and outcome.startswith("SKIP:"):
        print(f"[SKIP] live {name} ({outcome[5:].strip()})")
        return True
    print(f"[FAIL] live {name}")
    return False


def _live_skip_reason(result: subprocess.CompletedProcess) -> str | None:
    if result.returncode in (4, 5):
        detail = (result.stderr or "").strip().splitlines()
        return detail[0][:160] if detail else f"exit {result.returncode}"
    stderr_lower = (result.stderr or "").lower()
    if any(
        marker in stderr_lower
        for marker in (
            "blocked",
            "access denied",
            "network error",
            "timed out",
            "http 403",
            "http 406",
            "http 429",
            "http 500",
            "http 502",
            "http 503",
            "http 504",
        )
    ):
        detail = (result.stderr or "").strip().splitlines()
        return detail[0][:160] if detail else "upstream blocked/unavailable"
    return None


def test_auth_status_json_uncached_and_stale_never_launches_browser():
    module = load_cli()

    def forbid_browser_login(*_args, **_kwargs):
        raise AssertionError("auth status must never launch browser_login")

    module.browser_login = forbid_browser_login

    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "cookies.json"
        module.session_file = lambda: path

        # Uncached --json must emit valid JSON, not plain text.
        out = io.StringIO()
        with redirect_stdout(out):
            module.cmd_auth_status(module.argparse.Namespace(json=True))
        uncached = json.loads(out.getvalue())
        assert uncached["authenticated"] is False
        assert uncached["cached"] is False
        assert uncached["session_file"] == str(path)

        # Mismatched/malformed cache file must not launch browser login.
        path.write_text("{}")
        out = io.StringIO()
        with redirect_stdout(out):
            module.cmd_auth_status(module.argparse.Namespace(json=True))
        mismatched = json.loads(out.getvalue())
        assert mismatched["authenticated"] is False

        # Validly bound cache that returns HTTP 401 must not launch browser login.
        account_hash = module.account_cache_key("member@example.nz")
        path.write_text(
            json.dumps(
                {
                    "schema_version": "1",
                    "account_hash": account_hash,
                    "cookies": [
                        {
                            "name": "session",
                            "value": "stale",
                            "domain": "www.woolworths.co.nz",
                            "path": "/",
                        }
                    ],
                }
            )
        )
        with mock.patch.dict(os.environ, {"WOOLWORTHS_USERNAME": "member@example.nz"}):

            def fake_401(_request, timeout=25):
                raise urllib.error.HTTPError(
                    "https://www.woolworths.co.nz/api/v1/bff/get-user",
                    401,
                    "Unauthorized",
                    {},
                    io.BytesIO(b'{"message":"expired"}'),
                )

            module.urllib.request.urlopen = fake_401
            out = io.StringIO()
            with redirect_stdout(out):
                module.cmd_auth_status(module.argparse.Namespace(json=True))
            stale_json = json.loads(out.getvalue())
            assert stale_json["authenticated"] is False
            assert stale_json["cached"] is True

            try:
                module.cmd_auth_status(module.argparse.Namespace(json=False))
            except SystemExit as exc:
                assert exc.code == 1
            else:
                raise AssertionError("stale text auth status must exit 1")

            # Valid authenticated response still succeeds.
            class ValidAuthResponse:
                headers = {}

                def __enter__(self):
                    return self

                def __exit__(self, *_args):
                    return False

                def read(self):
                    return b'{"isAuthenticated": true}'

            module.urllib.request.urlopen = lambda _request, timeout=25: ValidAuthResponse()
            out = io.StringIO()
            with redirect_stdout(out):
                module.cmd_auth_status(module.argparse.Namespace(json=True))
            valid_json = json.loads(out.getvalue())
            assert valid_json["authenticated"] is True
            assert valid_json["cached"] is True

    print("[PASS] fixture auth status JSON and stale-session safety")
    return True


results.append(
    test(
        "fixture auth status json and stale session safety",
        test_auth_status_json_uncached_and_stale_never_launches_browser,
    )
)


def test_update_commands_require_quantity():
    module = load_cli()
    parser = module.build_parser(include_account=True)

    # list-add and cart-add keep default quantity=1.
    assert parser.parse_args(["list-add", "fixture-list", "705692"]).quantity == 1
    assert parser.parse_args(["cart-add", "705692"]).quantity == 1

    # list-update and cart-update must require --quantity.
    for argv in (
        ["list-update", "fixture-list", "705692"],
        ["cart-update", "705692"],
    ):
        err = io.StringIO()
        try:
            with redirect_stderr(err):
                parser.parse_args(argv)
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError(f"{argv[0]} must require --quantity")

    assert (
        parser.parse_args(
            ["list-update", "fixture-list", "705692", "--quantity", "4"]
        ).quantity
        == 4
    )
    assert parser.parse_args(["cart-update", "705692", "--quantity", "2"]).quantity == 2
    print("[PASS] fixture update commands require --quantity")
    return True


results.append(
    test(
        "fixture update commands require --quantity",
        test_update_commands_require_quantity,
    )
)


def test_non_positive_page_and_limit_rejected():
    module = load_cli()
    parser = module.build_parser(include_account=False)
    for argv in (
        ["specials", "cheese", "--page", "0"],
        ["specials", "cheese", "--limit", "0"],
        ["search", "milk", "--page", "0"],
        ["browse", "1-E5BEE36E", "--limit", "-1"],
    ):
        err = io.StringIO()
        try:
            with redirect_stderr(err):
                parser.parse_args(argv)
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError(f"expected exit 2 for {argv}")

    # Direct cmd_specials / products_query calls also fail closed with exit 2.
    for fn, args in (
        (
            module.cmd_specials,
            (module.argparse.Namespace(query="cheese", page=0, limit=3, json=True),),
        ),
        (
            module.products_query,
            ("search",),
        ),
    ):
        err = io.StringIO()
        try:
            with redirect_stderr(err):
                if fn is module.products_query:
                    fn("search", search="milk", page=0, limit=3)
                else:
                    fn(*args)
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError(f"expected SystemExit(2) from {fn.__name__}")

    print("[PASS] fixture non-positive --page and --limit rejected")
    return True


results.append(
    test(
        "fixture non-positive --page and --limit rejected",
        test_non_positive_page_and_limit_rejected,
    )
)


def test_club_price_only_offers_preserved():
    graph = load_graphql_api()
    cli = load_cli()

    club_summary = graph.parse_product_summary(
        {
            "__typename": "ProductSummary",
            "sku": "900001",
            "productName": "Club Price Cheese",
            "brand": "Example",
            "slug": "club-price-cheese",
            "variants": [
                {
                    "variantKey": "900001-EA",
                    "name": "500g",
                    "variantPrice": {
                        "sellingPrice": 6.5,
                        "wasPrice": 8.0,
                        "isSpecial": False,
                        "isClubPrice": True,
                        "savedAmount": 1.5,
                        "currency": "NZD",
                    },
                }
            ],
        }
    )
    assert club_summary["is_club_price"] is True
    assert club_summary["is_special"] is True

    club_detail = graph.parse_product_detail(
        {
            "data": {
                "My": {
                    "product": {
                        "key": "900001",
                        "name": "Club Price Cheese",
                        "brand": "Example",
                        "slug": "club-price-cheese",
                        "variants": [
                            {
                                "key": "900001-EA",
                                "sku": "900001",
                                "name": "500g",
                                "variantPrice": {
                                    "sellingPrice": 6.5,
                                    "wasPrice": 8.0,
                                    "isSpecial": False,
                                    "isClubPrice": True,
                                    "savedAmount": 1.5,
                                    "currency": "NZD",
                                },
                            }
                        ],
                    }
                }
            }
        }
    )
    assert club_detail["is_club_price"] is True
    assert club_detail["is_special"] is True

    emitted = []
    cli.graphql_json = lambda _request: {}
    cli.parse_graphql = lambda *_args, **_kwargs: {
        "products": [
            {"sku": "regular-1", "is_special": False, "is_club_price": False},
            {"sku": "club-1", "is_special": False, "is_club_price": True},
            {"sku": "special-1", "is_special": True, "is_club_price": False},
        ],
        "total": 3,
        "page": 1,
        "page_size": 24,
        "total_pages": 1,
    }
    cli.emit = lambda data, _as_json: emitted.append(data)
    cli.cmd_specials(
        cli.argparse.Namespace(query="cheese", page=1, limit=5, json=True)
    )
    assert [item["sku"] for item in emitted[0]["products"]] == ["club-1", "special-1"]
    label = cli.price_label(
        {
            "price": 8.0,
            "sale_price": 6.5,
            "is_special": False,
            "is_club_price": True,
        }
    )
    assert "special" in label and "club" in label
    print("[PASS] fixture Club-Price-only offers preserved in specials")
    return True


results.append(
    test(
        "fixture Club-Price-only offers preserved",
        test_club_price_only_offers_preserved,
    )
)


def test_akamai_http_500_classified_as_blocked():
    cli = load_cli()
    graph = load_graphql_api()
    req = graph.product_search_request(mode="keyword", value="milk", page=1, limit=3)

    akamai_html = (
        b"<HTML><HEAD><TITLE>Access Denied</TITLE></HEAD><BODY>"
        b"<H1>Access Denied</H1>Reference #18.deadbeef "
        b"errors.edgesuite.net/18.deadbeef</BODY></HTML>"
    )

    def raise_akamai(*_args, **_kwargs):
        cause = urllib.error.HTTPError(
            "https://www.woolworths.co.nz/api/graphql?op-name=ProductSearch",
            500,
            "Internal Server Error",
            {},
            io.BytesIO(akamai_html),
        )
        raise cli.nzfetch.FetchError("HTTP 500 from https://www.woolworths.co.nz/api/graphql") from cause

    with mock.patch.object(cli.nzfetch, "fetch_json", side_effect=raise_akamai):
        err = io.StringIO()
        try:
            with redirect_stderr(err):
                cli.graphql_json(req)
        except SystemExit as exc:
            assert exc.code == 4
            assert "blocked" in err.getvalue().lower()
        else:
            raise AssertionError("Akamai HTTP 500 must fail closed with exit 4")

    def raise_real_500(*_args, **_kwargs):
        cause = urllib.error.HTTPError(
            "https://www.woolworths.co.nz/api/graphql?op-name=ProductSearch",
            500,
            "Internal Server Error",
            {},
            io.BytesIO(b"Internal Server Error"),
        )
        raise cli.nzfetch.FetchError("HTTP 500 from https://www.woolworths.co.nz/api/graphql") from cause

    with mock.patch.object(cli.nzfetch, "fetch_json", side_effect=raise_real_500):
        err = io.StringIO()
        try:
            with redirect_stderr(err):
                cli.graphql_json(req)
        except SystemExit as exc:
            assert exc.code == 5
        else:
            raise AssertionError("Generic HTTP 500 must fail closed with exit 5")

    err = io.StringIO()
    try:
        with redirect_stderr(err):
            cli.parse_graphql(
                cli.graphql_api.parse_product_search, {"data": {"My": {}}}
            )
    except SystemExit as exc:
        assert exc.code == 6
    else:
        raise AssertionError("GraphQL contract error must fail closed with exit 6")

    print("[PASS] fixture Akamai HTTP 500 block and exit-code classification")
    return True


results.append(
    test(
        "fixture Akamai HTTP 500 block classification",
        test_akamai_http_500_classified_as_blocked,
    )
)


# --- Offline end-to-end exit-code fixtures --------------------------------
# These drive cli.main() through the real nzfetch transport by patching only
# urllib (urlopen / OpenerDirector.open), so block/outage classification is
# exercised exactly as it runs live.

ACCOUNT_ENV_KEYS = ("WOOLWORTHS_USERNAME", "WOOLWORTHS_EMAIL", "WOOLWORTHS_PASSWORD")
GRAPHQL_URL = "https://www.woolworths.co.nz/api/graphql?op-name=ProductSearch"


class _FakeResponse:
    def __init__(self, body: bytes, content_type: str, url: str):
        self._stream = io.BytesIO(body)
        self.headers = {"Content-Type": content_type}
        self._url = url

    def read(self, n: int = -1) -> bytes:
        return self._stream.read(n)

    def geturl(self) -> str:
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def _respond(status: int, body: bytes, content_type: str = "application/json"):
    def responder(request):
        url = request.full_url if hasattr(request, "full_url") else str(request)
        if status != 200:
            raise urllib.error.HTTPError(
                url, status, "upstream", {"Content-Type": content_type}, io.BytesIO(body)
            )
        return _FakeResponse(body, content_type, url)

    return responder


def _socket_error(_request):
    raise OSError("connection reset by peer")


def run_cli_offline(argv: list, responder=None, env: dict | None = None):
    """Run cli.main(argv) in-process; return (exit_code, stdout, stderr)."""
    cli = load_cli()

    def forbid_browser_login(*_args, **_kwargs):
        raise AssertionError("offline fixtures must never launch browser_login")

    cli.browser_login = forbid_browser_login

    def no_network(*_args, **_kwargs):
        raise AssertionError(f"unexpected network call for {argv}")

    handler = responder or no_network

    def opener_open(_self, request, *args, **kwargs):
        return handler(request)

    def urlopen(request, *args, **kwargs):
        return handler(request)

    clean_env = {k: v for k, v in os.environ.items() if k not in ACCOUNT_ENV_KEYS}
    clean_env.pop("FETCH_PROXY", None)
    clean_env.update(env or {})
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with mock.patch.dict(os.environ, clean_env, clear=True), mock.patch.object(
        urllib.request.OpenerDirector, "open", opener_open
    ), mock.patch.object(urllib.request, "urlopen", urlopen):
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = cli.main(argv) or 0
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
    return code, out.getvalue(), err.getvalue()


def _expect(argv, responder, code, *, stdout_has=None, stderr_has=None, env=None):
    got, out, err = run_cli_offline(argv, responder, env=env)
    assert "Traceback" not in err, f"{argv}: traceback\n{err}"
    assert got == code, f"{argv}: expected exit {code}, got {got}; stderr={err[:200]!r}"
    if stdout_has:
        assert stdout_has in out, f"{argv}: {stdout_has!r} not in stdout {out[:300]!r}"
    if stderr_has:
        assert stderr_has in err.lower(), f"{argv}: {stderr_has!r} not in stderr {err[:300]!r}"
    return out


FIXTURES = SKILL_DIR / "tests" / "fixtures"
AKAMAI_ENTITY_PAGE = (FIXTURES / "akamai-access-denied.html").read_bytes()
PRODUCTS_JSON = (FIXTURES / "graphql-products.json").read_bytes()


def _club_only_products() -> bytes:
    payload = json.loads(PRODUCTS_JSON)
    results = payload["data"]["My"]["products"]["results"]
    special = results[0]

    def variant(sku, selling, was, is_special, is_club):
        item = json.loads(json.dumps(special))
        item["sku"] = sku
        item["productName"] = f"Synthetic Cheese {sku}"
        item["variants"][0]["variantKey"] = f"{sku}-EA"
        price = item["variants"][0]["variantPrice"]
        price.update(
            sellingPrice=selling,
            wasPrice=was,
            isSpecial=is_special,
            isClubPrice=is_club,
            savedAmount=round(was - selling, 2),
        )
        return item

    payload["data"]["My"]["products"]["results"] = [
        variant("900001", 6.5, 8.0, False, True),
        variant("900002", 9.0, 9.0, False, False),
        special,
    ]
    payload["data"]["My"]["products"]["totalCount"] = 3
    return json.dumps(payload).encode("utf-8")


def test_akamai_entity_encoded_access_denied_is_blocked():
    # Failing input from the QA review: Akamai's real template entity-encodes
    # its markers; HTTP 500 with that body must be exit 4 blocked, not exit 5.
    responder = _respond(500, AKAMAI_ENTITY_PAGE, "text/html")
    for argv in (
        ["search", "milk", "--json"],
        ["specials", "cheese", "--json"],
        ["browse", "1-E5BEE36E", "--json"],
        ["product", "705692", "--json"],
    ):
        _expect(argv, responder, 4, stderr_has="blocked: akamai access denied")
    assert load_cli().looks_like_akamai_denial(AKAMAI_ENTITY_PAGE)
    print("[PASS] fixture entity-encoded Akamai Access Denied HTTP 500 -> exit 4")
    return True


def test_offline_probe_rows():
    ok = _respond(200, PRODUCTS_JSON)
    # Regression rows: real fixture still parses through the full transport.
    out = _expect(["search", "milk", "--json", "--limit", "2"], ok, 0)
    assert [p["sku"] for p in json.loads(out)["products"]] == ["705692"]
    _expect(["search", "milk", "--limit", "2"], ok, 0, stdout_has="$3.90 special (was $4.50)")
    _expect(["specials", "--limit", "2", "--json"], ok, 0)
    _expect(["browse", "1-E5BEE36E", "--limit", "1", "--json"], ok, 0)
    club = _respond(200, _club_only_products())
    _expect(["search", "cheese"], club, 0, stdout_has="$6.50 special (was $8.00) club")
    out = _expect(["specials", "cheese", "--json"], club, 0)
    assert sorted(p["sku"] for p in json.loads(out)["products"]) == ["705692", "900001"]

    # Hostile rows.
    _expect(["search", "milk", "--json"], _respond(403, b"Forbidden", "text/html"), 4, stderr_has="blocked")
    denied_200 = b"<html><head><title>Access Denied</title></head><body>Access Denied</body></html>"
    _expect(["search", "milk", "--json"], _respond(200, denied_200, "text/html"), 4, stderr_has="blocked")
    _expect(
        ["search", "milk", "--json"],
        _respond(500, b"Internal Server Error", "text/plain"),
        5,
        stderr_has="network error",
    )
    _expect(["search", "milk", "--json"], _socket_error, 5, stderr_has="network error")
    for body in (b"{}", b'{"data":null}'):
        _expect(["search", "milk", "--json"], _respond(200, body), 6)
    # The PR's own de-entitised Access Denied form stays blocked.
    plain = (
        b"<HTML><HEAD><TITLE>Access Denied</TITLE></HEAD><BODY><H1>Access Denied</H1>"
        b"Reference #18.deadbeef errors.edgesuite.net/18.deadbeef</BODY></HTML>"
    )
    _expect(["search", "milk", "--json"], _respond(500, plain, "text/html"), 4, stderr_has="blocked")

    # Invalid input and gating rows never reach the network.
    for argv in (
        ["specials", "cheese", "--limit", "0"],
        ["specials", "cheese", "--page", "0"],
        ["search", "milk", "--page", "-1"],
    ):
        _expect(argv, None, 2)
    creds = {"WOOLWORTHS_USERNAME": "member@example.nz", "WOOLWORTHS_PASSWORD": "fixture"}
    for quantity in ("nan", "0"):
        _expect(["cart-update", "705692", "--quantity", quantity], None, 2, env=creds)
    _expect(["auth", "status", "--json"], None, 2, stderr_has="invalid choice")
    _expect(["cart-update", "705692", "--quantity", "2"], None, 2, stderr_has="invalid choice")
    print("[PASS] fixture offline probe rows (regression, hostile, gating)")
    return True


def test_akamai_detection_requires_challenge_page():
    # Nearby inputs: a vendor string inside a normal or JSON error must not be
    # treated as a bot wall.
    json_500 = json.dumps(
        {"errors": [{"message": "Access Denied", "extensions": {"cdn": "akamai"}}]}
    ).encode("utf-8")
    _expect(["search", "milk", "--json"], _respond(500, json_500), 5, stderr_has="network error")
    big_page = (
        b"<html><head><title>Something went wrong</title>"
        b'<script src="/akamai-boomerang.js"></script><!-- errors.edgesuite.net --></head>'
        b"<body><p>Access denied to Reference #18.abc is not the cause.</p>"
        + b"<p>padding</p>" * 400
        + b"</body></html>"
    )
    _expect(["search", "milk", "--json"], _respond(500, big_page, "text/html"), 5, stderr_has="network error")
    titled_only = b"<html><head><title>Server Error</title></head><body>Reference&#32;&#35;18&#46;ab</body></html>"
    _expect(["search", "milk", "--json"], _respond(500, titled_only, "text/html"), 5)
    spaced = AKAMAI_ENTITY_PAGE.replace(b"<TITLE>Access Denied</TITLE>", b"<title>\n  Access   Denied </title>")
    _expect(["search", "milk", "--json"], _respond(500, spaced, "text/html"), 4, stderr_has="blocked")
    print("[PASS] fixture Akamai detection requires a real challenge page")
    return True


results.append(
    test(
        "fixture entity-encoded Akamai Access Denied is blocked",
        test_akamai_entity_encoded_access_denied_is_blocked,
    )
)
results.append(test("fixture offline probe rows", test_offline_probe_rows))
results.append(
    test(
        "fixture Akamai detection requires a challenge page",
        test_akamai_detection_requires_challenge_page,
    )
)


def test_help():
    result = run(["--help"])
    return result.returncode == 0


results.append(test("--help exits 0", test_help))

_search_sku = "705692"


def test_search():
    global _search_sku
    result = run(["search", "milk", "--limit", "3", "--json"])
    if result.returncode != 0:
        reason = _live_skip_reason(result)
        if reason:
            return f"SKIP: {reason}"
        print(f"  stderr: {result.stderr[:200]}")
        return False
    search = json.loads(result.stdout)
    if not isinstance(search.get("products"), list) or len(search["products"]) < 1:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected Woolworths search JSON to include products[]")
        return False
    sku = search["products"][0].get("sku")
    if sku:
        _search_sku = str(sku)
    return True


results.append(run_live("search milk returns products[]", test_search))


_category_key = ""


def test_categories_and_browse():
    global _category_key
    result = run(["categories", "--json"])
    if result.returncode != 0:
        reason = _live_skip_reason(result)
        if reason:
            return f"SKIP: {reason}"
        print(f"  stderr: {result.stderr[:200]}")
        return False
    categories = json.loads(result.stdout)
    children = categories.get("children") or []
    if not children or not children[0].get("key"):
        print("  Expected Woolworths categories JSON to include children[].key")
        return False
    _category_key = str(children[0]["key"])
    result = run(["browse", _category_key, "--limit", "2", "--json"])
    if result.returncode != 0:
        reason = _live_skip_reason(result)
        if reason:
            return f"SKIP: {reason}"
        print(f"  stderr: {result.stderr[:200]}")
        return False
    browse = json.loads(result.stdout)
    return isinstance(browse.get("products"), list) and bool(browse["products"])


results.append(run_live("categories feed browse keys", test_categories_and_browse))


def test_product():
    result = run(["product", _search_sku, "--json"])
    if result.returncode != 0:
        reason = _live_skip_reason(result)
        if reason:
            return f"SKIP: {reason}"
        print(f"  stderr: {result.stderr[:200]}")
        return False
    product = json.loads(result.stdout)
    if not isinstance(product.get("products"), list) or len(product["products"]) < 1:
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected Woolworths product JSON to include a SKU product")
        return False
    if not product["products"][0].get("sku"):
        print("  Expected Woolworths product JSON to include a SKU product")
        return False
    return True


results.append(run_live("product <sku> returns products[].sku", test_product))


def test_specials():
    result = run(["specials", "cheese", "--limit", "3", "--json"])
    if result.returncode != 0:
        reason = _live_skip_reason(result)
        if reason:
            return f"SKIP: {reason}"
        print(f"  stderr: {result.stderr[:200]}")
        return False
    specials = json.loads(result.stdout)
    if not isinstance(specials.get("products"), list):
        print(f"  stdout: {result.stdout[:200]}")
        print("  Expected Woolworths specials JSON to include products[]")
        return False
    return True


results.append(run_live("specials cheese returns products[]", test_specials))

if all(results):
    sys.exit(0)
else:
    print(f"{results.count(False)} test(s) failed.")
    sys.exit(1)
