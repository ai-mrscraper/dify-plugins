import asyncio
import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, quote_plus, urlsplit

import httpx
import pytest
import yaml
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from common.client import MrscraperAPIError, MrscraperClient
from common.parameters import PARAMETERS
from common.validation import ParameterValidationError
from provider.mrscraper import MrscraperProvider
from tools.mrscraper_get_screenshot import MrscraperGetScreenshotTool
from tools.mrscraper_scrape_brand import MrscraperScrapeBrandTool
from tools.mrscraper_scrape_html import MrscraperScrapeHtmlTool
from tools.mrscraper_scrape_json import MrscraperScrapeJsonTool
from tools.mrscraper_scrape_markdown import MrscraperScrapeMarkdownTool
from tools.mrscraper_status import MrscraperStatusTool
from tools.mrscraper_web_search import MrscraperWebSearchTool

ROOT = Path(__file__).parents[1]
TOKEN = "test-api-token+secret"
URL = "https://example.com"
TOOLS = {
    "status": MrscraperStatusTool,
    "scrape_html": MrscraperScrapeHtmlTool,
    "scrape_markdown": MrscraperScrapeMarkdownTool,
    "get_screenshot": MrscraperGetScreenshotTool,
    "scrape_brand": MrscraperScrapeBrandTool,
    "scrape_json": MrscraperScrapeJsonTool,
    "web_search": MrscraperWebSearchTool,
}
SHARED_DEFAULT_QUERY = {"timeout": "300", "saveResult": "true", "maxAge": "0"}
LOADING_DEFAULT_QUERY = {"warmStart": "false", "blockResources": "false"}
COOKIES = "cookie_name=value"
# Options from earlier releases that the Scraper API reference no longer lists.
REMOVED = {
    "super": True,
    "wait_until": "load",
    "proxy_country": "sg",
    "proxy": "http://proxy.example.com:8080",
    "return_cookie": True,
    "markdown": True,
    # Removed inputs: results are always saved, and the page tools take no action.
    "save_result": False,
    "action": "flow",
}
REMOVED_WIRE = {"super", "waitUntil", "proxyCountry", "proxy", "returnCookie", "action"}


@pytest.fixture
def transport(monkeypatch: pytest.MonkeyPatch):
    """Serve plugin HTTP requests from an in-memory handler."""
    requests: list[httpx.Request] = []

    def default(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"items": ["result"]})

    responder: Callable[[httpx.Request], httpx.Response] = default

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return responder(request)

    def configure(handler: Callable[[httpx.Request], httpx.Response]) -> list[httpx.Request]:
        nonlocal responder
        responder = handler
        return requests

    monkeypatch.setattr(MrscraperClient, "transport", httpx.MockTransport(handle))
    yield configure, requests


def _invoke(operation: str, parameters: dict[str, Any]) -> list:
    return list(TOOLS[operation].from_credentials({"api_token": TOKEN})._invoke(parameters))


def _query(request: httpx.Request) -> dict[str, str]:
    return dict(request.url.params)


def _assert_authenticated(request: httpx.Request, timeout: float) -> None:
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
    assert request.headers["x-api-token"] == TOKEN
    assert request.headers["accept"] == "application/json"
    assert "token" not in request.url.params
    assert TOKEN not in str(request.url)
    assert request.extensions["timeout"]["read"] == timeout


def test_status_returns_the_raw_account_body_unchanged(transport) -> None:
    configure, requests = transport
    body = {
        "message": "Example response",
        "data": {
            "id": "ACCOUNT_ID",
            "tokenLimit": 100000,
            "tokenUsage": 2500,
            "stripeStatus": "active",
            "user": {"name": "Example user", "email": "user@example.com", "isVerified": True},
            "subscriptionItem": {"name": "Example plan", "tokenLimit": 100000},
            "scraperAllowance": {"remaining": 97500, "plans": [{"remaining": 97500}]},
        },
    }
    configure(
        lambda request: httpx.Response(
            200, json=body, headers={"set-cookie": "session=response-secret"}
        )
    )

    messages = _invoke("status", {})

    assert len(messages) == 1
    assert messages[0].type.value == "json"
    assert messages[0].message.json_object == body
    assert "response-secret" not in messages[0].model_dump_json()
    request = requests[0]
    assert request.method == "GET"
    assert str(request.url) == "https://api.app.mrscraper.com/api/v1/subscription-accounts"
    assert request.content == b""
    _assert_authenticated(request, 600)


def test_scrape_html_defaults_send_the_full_get_query_and_emit_text(transport) -> None:
    configure, requests = transport
    configure(
        lambda request: httpx.Response(
            200, text="<html>Example</html>", headers={"content-type": "text/html"}
        )
    )

    messages = _invoke("scrape_html", {"url": f" {URL} "})

    assert [message.type.value for message in messages] == ["text"]
    assert messages[0].message.text == "<html>Example</html>"
    request = requests[0]
    assert request.method == "GET"
    assert request.content == b""
    assert str(request.url.copy_with(query=None)) == "https://api.mrscraper.com/"
    query = _query(request)
    assert query == {
        "url": URL,
        "html": "true",
        "markdown": "false",
        **SHARED_DEFAULT_QUERY,
        **LOADING_DEFAULT_QUERY,
        "screenshot": "false",
    }
    assert list(query) == [
        "url",
        "html",
        "markdown",
        "timeout",
        "warmStart",
        "blockResources",
        "saveResult",
        "maxAge",
        "screenshot",
    ]
    _assert_authenticated(request, 330)


def test_scrape_html_sends_every_documented_control_in_order(transport) -> None:
    _, requests = transport

    _invoke(
        "scrape_html",
        {
            "url": URL,
            # A screenshot overrides this and sends browserRendering=true.
            "browser_rendering": "false",
            "timeout": 120.0,
            "warm_start": True,
            "block_resources": True,
            "wait_for_selector": " body ",
            "geo_code": "ID",
            "max_age": 3600000,
            "max_retries": 0,
            "screenshot": True,
            "token_cap": 20,
            "cookies": f" {COOKIES} ",
            **REMOVED,
        },
    )

    request = requests[0]
    query = _query(request)
    assert list(query.items()) == [
        ("url", URL),
        ("html", "true"),
        ("markdown", "false"),
        ("browserRendering", "true"),
        ("timeout", "120"),
        ("warmStart", "true"),
        ("blockResources", "true"),
        ("waitForSelector", "body"),
        ("geoCode", "id"),
        ("saveResult", "true"),
        ("tokenCap", "20"),
        ("maxAge", "3600000"),
        ("maxRetries", "0"),
        ("screenshot", "true"),
        ("cookies", COOKIES),
    ]
    assert request.url.query.decode().endswith("&screenshot=true&cookies=cookie_name%3Dvalue")
    _assert_authenticated(request, 150)


# Reference requests from the MrScraper standard: the same input must send the same query.
REFERENCE_REQUESTS = {
    "scrape_html": (
        {
            "url": URL,
            "browser_rendering": "true",
            "warm_start": True,
            "wait_for_selector": "body",
            "timeout": 120,
            "token_cap": 20,
            "cookies": COOKIES,
        },
        "url=https%3A%2F%2Fexample.com&html=true&markdown=false&browserRendering=true&timeout=120"
        "&warmStart=true&blockResources=false&waitForSelector=body&saveResult=true&tokenCap=20"
        "&maxAge=0&screenshot=false&cookies=cookie_name%3Dvalue",
    ),
    "scrape_markdown": (
        {
            "url": URL,
            "warm_start": True,
            "max_age": 86400000,
            "token_cap": 20,
            "cookies": COOKIES,
        },
        "url=https%3A%2F%2Fexample.com&markdown=true&html=false&screenshot=false&timeout=300"
        "&warmStart=true&blockResources=false&saveResult=true&tokenCap=20&maxAge=86400000"
        "&cookies=cookie_name%3Dvalue",
    ),
    "get_screenshot": (
        {"url": URL, "screenshot": "top", "timeout": 120, "token_cap": 20, "cookies": COOKIES},
        "url=https%3A%2F%2Fexample.com&screenshot=top&html=false&markdown=false"
        "&browserRendering=true&timeout=120&saveResult=true&tokenCap=20&maxAge=0"
        "&cookies=cookie_name%3Dvalue",
    ),
    "scrape_json": (
        {"url": URL, "prompt": "...", "browser_rendering": "true", "token_cap": 20},
        "url=https%3A%2F%2Fexample.com&prompt=...&agent=general&html=true&browserRendering=true"
        "&timeout=300&warmStart=false&blockResources=false&saveResult=true&tokenCap=20&maxAge=0"
        "&screenshot=false",
    ),
}


@pytest.mark.parametrize("operation", list(REFERENCE_REQUESTS))
def test_reference_requests_send_the_exact_standard_query(transport, operation: str) -> None:
    _, requests = transport
    parameters, expected = REFERENCE_REQUESTS[operation]

    _invoke(operation, parameters)

    assert requests[0].method == "GET"
    assert requests[0].url.query.decode() == expected


@pytest.mark.parametrize(
    ("value", "sent"),
    [
        (None, None),
        ("", None),
        ("auto", None),
        ("true", "true"),
        ("false", "false"),
        (True, "true"),
        (False, "false"),
    ],
)
@pytest.mark.parametrize("operation", ["scrape_html", "scrape_markdown", "scrape_json"])
def test_browser_rendering_is_omitted_unless_set(transport, operation, value, sent) -> None:
    _, requests = transport

    _invoke(operation, {"url": URL, "browser_rendering": value})

    assert _query(requests[0]).get("browserRendering") == sent


@pytest.mark.parametrize(
    ("value", "sent"),
    [
        (None, "false"),
        ("", "false"),
        (False, "false"),
        (True, "true"),
        ("false", "false"),
        ("true", "true"),
        ("FALSE", "false"),
        ("True", "true"),
        # A saved capture value counts as true.
        ("full", "true"),
        ("top", "true"),
        ("100x100", "true"),
        ("1280x800", "true"),
        ("1920x1080-75", "true"),
        ("3840x3840-300", "true"),
        ("1280x800-25", "true"),
    ],
)
def test_scrape_html_screenshot_is_a_boolean(transport, value, sent) -> None:
    _, requests = transport

    _invoke("scrape_html", {"url": URL, "screenshot": value})

    query = _query(requests[0])
    assert query["screenshot"] == sent
    assert list(query)[-1] == "screenshot"
    # A screenshot sends browserRendering=true; without one, rendering stays omitted.
    assert query.get("browserRendering") == (None if sent == "false" else "true")


@pytest.mark.parametrize("rendering", [None, "", "auto", "true", "false", True, False])
@pytest.mark.parametrize("capture", [True, "true", "full"])
def test_scrape_html_screenshot_always_sends_browser_rendering(
    transport, capture, rendering
) -> None:
    _, requests = transport

    _invoke("scrape_html", {"url": URL, "screenshot": capture, "browser_rendering": rendering})

    query = _query(requests[0])
    assert query["browserRendering"] == "true"
    assert list(query)[:4] == ["url", "html", "markdown", "browserRendering"]
    assert query["screenshot"] == "true"


@pytest.mark.parametrize(
    ("rendering", "sent"), [(None, None), ("auto", None), ("true", "true"), ("false", "false")]
)
@pytest.mark.parametrize("screenshot", [False, "false"])
def test_scrape_html_without_screenshot_keeps_browser_rendering_input(
    transport, screenshot, rendering, sent
) -> None:
    _, requests = transport

    _invoke("scrape_html", {"url": URL, "screenshot": screenshot, "browser_rendering": rendering})

    query = _query(requests[0])
    assert query.get("browserRendering") == sent
    assert query["screenshot"] == "false"


def test_invalid_browser_rendering_is_rejected_even_with_a_screenshot(transport) -> None:
    _, requests = transport

    with pytest.raises(ParameterValidationError):
        _invoke("scrape_html", {"url": URL, "screenshot": True, "browser_rendering": "maybe"})
    with pytest.raises(ParameterValidationError):
        _invoke("scrape_html", {"url": URL, "wait_for_selector": "body", "browser_rendering": 1})

    assert requests == []


@pytest.mark.parametrize("rendering", [None, "", "auto", "true", "false", True, False])
@pytest.mark.parametrize("operation", ["scrape_html", "scrape_markdown", "scrape_json"])
def test_wait_for_selector_forces_browser_rendering(transport, operation, rendering) -> None:
    _, requests = transport

    _invoke(operation, {"url": URL, "wait_for_selector": " body ", "browser_rendering": rendering})

    query = _query(requests[0])
    assert query["browserRendering"] == "true"
    assert query["waitForSelector"] == "body"


@pytest.mark.parametrize("selector", [None, "", "   "])
@pytest.mark.parametrize("operation", ["scrape_html", "scrape_markdown", "scrape_json"])
def test_empty_wait_for_selector_is_omitted_and_keeps_browser_rendering(
    transport, operation, selector
) -> None:
    _, requests = transport

    _invoke(operation, {"url": URL, "wait_for_selector": selector, "browser_rendering": "false"})

    query = _query(requests[0])
    assert "waitForSelector" not in query
    assert query["browserRendering"] == "false"


def test_wait_for_selector_sends_browser_rendering_in_its_slot(transport) -> None:
    _, requests = transport

    _invoke(
        "scrape_markdown",
        {"url": URL, "browser_rendering": "false", "wait_for_selector": "#content"},
    )

    assert list(_query(requests[0]).items()) == [
        ("url", URL),
        ("markdown", "true"),
        ("html", "false"),
        ("screenshot", "false"),
        ("browserRendering", "true"),
        ("timeout", "300"),
        ("warmStart", "false"),
        ("blockResources", "false"),
        ("waitForSelector", "#content"),
        ("saveResult", "true"),
        ("maxAge", "0"),
    ]


def test_scrape_json_screenshot_does_not_force_browser_rendering(transport) -> None:
    _, requests = transport

    _invoke("scrape_json", {"url": URL, "screenshot": True})

    query = _query(requests[0])
    assert query["screenshot"] == "true"
    assert "browserRendering" not in query


def test_scrape_markdown_defaults_return_markdown_text(transport) -> None:
    configure, requests = transport
    configure(
        lambda request: httpx.Response(
            200, text="# Example page", headers={"content-type": "text/markdown; charset=utf-8"}
        )
    )

    messages = _invoke("scrape_markdown", {"url": URL, "html": True, "screenshot": "top"})

    assert messages[0].message.text == "# Example page"
    request = requests[0]
    query = _query(request)
    assert query == {
        "url": URL,
        "markdown": "true",
        "html": "false",
        "screenshot": "false",
        **SHARED_DEFAULT_QUERY,
        **LOADING_DEFAULT_QUERY,
    }
    assert list(query)[:4] == ["url", "markdown", "html", "screenshot"]
    _assert_authenticated(request, 330)


def test_scrape_markdown_sends_rendering_and_cache_controls(transport) -> None:
    _, requests = transport

    _invoke(
        "scrape_markdown",
        {
            "url": URL,
            "browser_rendering": "true",
            "max_age": 86400000,
            "geo_code": "gb",
            "max_retries": 3,
            "token_cap": 20,
            "cookies": COOKIES,
        },
    )

    assert list(_query(requests[0]).items()) == [
        ("url", URL),
        ("markdown", "true"),
        ("html", "false"),
        ("screenshot", "false"),
        ("browserRendering", "true"),
        ("timeout", "300"),
        ("warmStart", "false"),
        ("blockResources", "false"),
        ("geoCode", "gb"),
        ("saveResult", "true"),
        ("tokenCap", "20"),
        ("maxAge", "86400000"),
        ("maxRetries", "3"),
        ("cookies", COOKIES),
    ]


def test_get_screenshot_always_sends_a_full_page_rendered_capture(transport) -> None:
    configure, requests = transport
    body = {"html": "<html>...</html>", "screenshot": "BASE64_PNG_DATA"}
    configure(lambda request: httpx.Response(200, json=body))

    messages = _invoke("get_screenshot", {"url": URL})

    assert messages[0].message.json_object == body
    request = requests[0]
    assert request.method == "GET"
    assert list(_query(request).items()) == [
        ("url", URL),
        ("screenshot", "full"),
        ("html", "false"),
        ("markdown", "false"),
        ("browserRendering", "true"),
        ("timeout", "300"),
        ("saveResult", "true"),
        ("maxAge", "0"),
    ]
    _assert_authenticated(request, 330)


def test_get_screenshot_sends_its_documented_controls_only(transport) -> None:
    _, requests = transport

    _invoke(
        "get_screenshot",
        {
            "url": URL,
            "screenshot": "1920x1080-75",
            "timeout": 120,
            "wait_for_selector": "#results",
            "geo_code": "DE",
            "max_age": 0,
            "max_retries": 1,
            "token_cap": 20,
            "cookies": COOKIES,
            # Not Get screenshot inputs: the outputs and rendering are fixed.
            "browser_rendering": "false",
            "warm_start": True,
            "block_resources": True,
            "html": False,
            "action": "flow",
            **REMOVED,
        },
    )

    assert list(_query(requests[0]).items()) == [
        ("url", URL),
        ("screenshot", "1920x1080-75"),
        ("html", "false"),
        ("markdown", "false"),
        ("browserRendering", "true"),
        ("timeout", "120"),
        ("waitForSelector", "#results"),
        ("geoCode", "de"),
        ("saveResult", "true"),
        ("tokenCap", "20"),
        ("maxAge", "0"),
        ("maxRetries", "1"),
        ("cookies", COOKIES),
    ]


@pytest.mark.parametrize(
    ("value", "sent"),
    [
        (None, "full"),
        ("", "full"),
        ("full", "full"),
        ("top", "top"),
        ("100x100", "100x100"),
        ("1280x800", "1280x800"),
        ("1920x1080-75", "1920x1080-75"),
        ("3840x3840-300", "3840x3840-300"),
        ("1280x800-25", "1280x800-25"),
    ],
)
def test_get_screenshot_sends_the_requested_area(transport, value, sent) -> None:
    _, requests = transport

    _invoke("get_screenshot", {"url": URL, "screenshot": value})

    query = _query(requests[0])
    assert list(query.items())[:5] == [
        ("url", URL),
        ("screenshot", sent),
        ("html", "false"),
        ("markdown", "false"),
        ("browserRendering", "true"),
    ]


@pytest.mark.parametrize(
    "value",
    [
        False,
        True,
        "false",
        "true",
        "FULL",
        "bottom",
        "99x800",
        "1280x3841",
        "1280x800-24",
        "1280x800-301",
        "12345x800",
        1280,
    ],
)
def test_get_screenshot_rejects_other_areas_before_http(transport, value) -> None:
    _, requests = transport

    with pytest.raises(ParameterValidationError, match="screenshot must be full, top"):
        _invoke("get_screenshot", {"url": URL, "screenshot": value})

    assert requests == []


@pytest.mark.parametrize(
    "value",
    ["1280x800\n", " 1280x800", "1280x800 ", "\u0661\u0662\u0668\u0660x800", "1280x800-75\n"],
)
@pytest.mark.parametrize("operation", ["scrape_html", "get_screenshot"])
def test_screenshot_viewports_must_be_exact_ascii(transport, operation, value) -> None:
    _, requests = transport

    with pytest.raises(ParameterValidationError, match="screenshot must be"):
        _invoke(operation, {"url": URL, "screenshot": value})

    assert requests == []


def test_scrape_brand_requests_the_brand_action_only(transport) -> None:
    configure, requests = transport
    body = {"data": {"status": "succeeded", "brand": {"name": "Example brand"}}}
    configure(lambda request: httpx.Response(200, json=body))

    messages = _invoke(
        "scrape_brand",
        {
            "url": URL,
            # Not Scrape brand inputs: the request sends the URL only.
            "timeout": 5,
            "warm_start": True,
            "geo_code": "GB",
            "max_age": 3600000,
            "token_cap": 20,
            "cookies": COOKIES,
        },
    )

    assert messages[0].message.json_object == body
    request = requests[0]
    assert request.method == "GET"
    assert list(_query(request).items()) == [
        ("action", "brand-scraping"),
        ("url", URL),
        ("bundle", "none"),
    ]
    _assert_authenticated(request, 120)


def test_scrape_json_defaults_use_the_general_agent_and_include_html(transport) -> None:
    configure, requests = transport
    body = {
        "success": True,
        "data": [{"title": "Example item"}],
        "html": "<html>",
        "screenshot": "",
    }
    configure(lambda request: httpx.Response(200, json=body))

    messages = _invoke("scrape_json", {"url": URL, "prompt": None})

    assert messages[0].message.json_object == body
    request = requests[0]
    assert request.method == "GET"
    assert request.content == b""
    assert list(_query(request).items()) == [
        ("url", URL),
        ("prompt", "Extract all data as complete as possible."),
        ("agent", "general"),
        ("html", "true"),
        ("timeout", "300"),
        ("warmStart", "false"),
        ("blockResources", "false"),
        ("saveResult", "true"),
        ("maxAge", "0"),
        ("screenshot", "false"),
    ]
    _assert_authenticated(request, 330)


def test_scrape_json_sends_loading_controls_and_boolean_screenshot(transport) -> None:
    _, requests = transport

    _invoke(
        "scrape_json",
        {
            "url": URL,
            "prompt": 'Extract the title. Json Schema: {"type":"object"}',
            "html": False,
            "browser_rendering": "true",
            "warm_start": True,
            "block_resources": True,
            "wait_for_selector": "body",
            "geo_code": "SG",
            "max_age": 60000,
            "max_retries": 2,
            "screenshot": True,
            "token_cap": 20,
            # Not a Scrape JSON input.
            "cookies": COOKIES,
            "action": "ignored",
            **REMOVED,
        },
    )

    assert list(_query(requests[0]).items()) == [
        ("url", URL),
        ("prompt", 'Extract the title. Json Schema: {"type":"object"}'),
        ("agent", "general"),
        ("html", "false"),
        ("browserRendering", "true"),
        ("timeout", "300"),
        ("warmStart", "true"),
        ("blockResources", "true"),
        ("waitForSelector", "body"),
        ("geoCode", "sg"),
        ("saveResult", "true"),
        ("tokenCap", "20"),
        ("maxAge", "60000"),
        ("maxRetries", "2"),
        ("screenshot", "true"),
    ]


def test_scrape_json_switches_to_post_above_eight_thousand_characters(transport) -> None:
    _, requests = transport
    prompt = "Extract every product. " + "x" * 8000

    _invoke("scrape_json", {"url": URL, "prompt": prompt, "timeout": 60, "token_cap": 20})

    request = requests[0]
    assert request.method == "POST"
    assert json.loads(request.content) == {"url": URL, "prompt": prompt, "agent": "general"}
    # Every other field stays in the query string, in the same order.
    assert list(_query(request).items()) == [
        ("html", "true"),
        ("timeout", "60"),
        ("warmStart", "false"),
        ("blockResources", "false"),
        ("saveResult", "true"),
        ("tokenCap", "20"),
        ("maxAge", "0"),
        ("screenshot", "false"),
    ]
    assert len(str(request.url)) <= 8000
    _assert_authenticated(request, 90)


# Like the CLI, the limit counts the whole GET URL, including the "/" before the query.
JSON_GET_PREFIX = "https://api.mrscraper.com/?url=https%3A%2F%2Fexample.com&prompt="
JSON_GET_SUFFIX = (
    "&agent=general&html=true&timeout=300&warmStart=false&blockResources=false"
    "&saveResult=true&maxAge=0&screenshot=false"
)


@pytest.mark.parametrize(("length", "method"), [(7999, "GET"), (8000, "GET"), (8001, "POST")])
def test_scrape_json_measures_the_whole_get_url_like_the_cli(transport, length, method) -> None:
    _, requests = transport
    prompt = "x" * (length - len(JSON_GET_PREFIX) - len(JSON_GET_SUFFIX))
    get_url = JSON_GET_PREFIX + prompt + JSON_GET_SUFFIX
    assert len(get_url) == length

    _invoke("scrape_json", {"url": URL, "prompt": prompt})

    request = requests[0]
    assert request.method == method
    if method == "GET":
        assert str(request.url) == get_url
        assert request.content == b""
    else:
        assert json.loads(request.content) == {"url": URL, "prompt": prompt, "agent": "general"}
        assert str(request.url) == (
            "https://api.mrscraper.com/?html=true&timeout=300&warmStart=false"
            "&blockResources=false&saveResult=true&maxAge=0&screenshot=false"
        )


def test_web_search_sends_a_get_websearch_action(transport) -> None:
    configure, requests = transport
    body = {
        "success": True,
        "message": "Example response",
        "data": [
            {
                "rank": 1,
                "title": "Example result",
                "url": URL,
                "description": "Example result description.",
                "source": "example.com",
            }
        ],
        "tokenUsage": 1,
    }
    configure(lambda request: httpx.Response(200, json=body))

    messages = _invoke(
        "web_search",
        {
            "query": " site:example.com documentation ",
            "country": "ID",
            "num_results": 20,
            # Not Web search inputs.
            "token_cap": 20,
            "cookies": COOKIES,
        },
    )

    assert messages[0].message.json_object == body
    request = requests[0]
    assert request.method == "GET"
    assert request.content == b""
    assert str(request.url.copy_with(query=None)) == "https://api.mrscraper.com/"
    assert list(_query(request).items()) == [
        ("action", "websearch"),
        ("query", "site:example.com documentation"),
        ("country", "id"),
        ("numResults", "20"),
    ]
    _assert_authenticated(request, 120)


def test_web_search_omits_country_unless_set_and_defaults_to_ten_results(transport) -> None:
    _, requests = transport

    _invoke("web_search", {"query": "example domain", "country": " ", "num_results": None})

    assert _query(requests[0]) == {
        "action": "websearch",
        "query": "example domain",
        "numResults": "10",
    }


@pytest.mark.parametrize("operation", ["scrape_html", "scrape_markdown", "scrape_json"])
def test_removed_options_never_reach_the_wire(transport, operation: str) -> None:
    _, requests = transport

    _invoke(operation, {"url": URL, **REMOVED})

    query = _query(requests[0])
    assert REMOVED_WIRE.isdisjoint(query)
    # Fixed fields cannot be changed through inputs.
    assert query["saveResult"] == "true"
    expected_markdown = {"scrape_html": "false", "scrape_markdown": "true"}.get(operation)
    assert query.get("markdown") == expected_markdown


PAGE_TOOLS = ["scrape_html", "scrape_markdown", "get_screenshot", "scrape_json"]
COOKIE_TOOLS = ["scrape_html", "scrape_markdown", "get_screenshot"]


@pytest.mark.parametrize(
    ("value", "sent"),
    [(None, None), ("", None), (1, "1"), (20, "20"), (20.0, "20"), (1_000_000, "1000000")],
)
@pytest.mark.parametrize("operation", PAGE_TOOLS)
def test_token_cap_is_sent_after_save_result_only_when_set(
    transport, operation, value, sent
) -> None:
    _, requests = transport

    _invoke(operation, {"url": URL, "token_cap": value})

    query = _query(requests[0])
    assert query.get("tokenCap") == sent
    names = list(query)
    expected = ["saveResult", "maxAge"] if sent is None else ["saveResult", "tokenCap", "maxAge"]
    start = names.index("saveResult")
    assert names[start : start + len(expected)] == expected


@pytest.mark.parametrize(
    ("value", "sent"),
    [(None, None), ("", None), ("   ", None), (COOKIES, COOKIES), (f"  {COOKIES}\n", COOKIES)],
)
@pytest.mark.parametrize("operation", COOKIE_TOOLS)
def test_cookies_are_trimmed_and_sent_last_only_when_set(transport, operation, value, sent) -> None:
    _, requests = transport

    _invoke(operation, {"url": URL, "cookies": value})

    query = _query(requests[0])
    assert query.get("cookies") == sent
    if sent is not None:
        assert list(query)[-1] == "cookies"
        assert requests[0].url.query.decode().endswith("&cookies=cookie_name%3Dvalue")


@pytest.mark.parametrize(
    ("operation", "parameters"),
    [
        ("status", {}),
        ("scrape_brand", {"url": URL}),
        ("scrape_json", {"url": URL}),
        ("web_search", {"query": "example"}),
    ],
)
def test_cookies_reach_only_html_markdown_and_screenshots(transport, operation, parameters) -> None:
    _, requests = transport

    _invoke(operation, parameters | {"cookies": COOKIES})

    assert "cookies" not in _query(requests[0])
    assert "cookie_name" not in str(requests[0].url)


@pytest.mark.parametrize(
    ("operation", "parameters"),
    [("status", {}), ("scrape_brand", {"url": URL}), ("web_search", {"query": "example"})],
)
def test_token_cap_reaches_only_the_page_tools(transport, operation, parameters) -> None:
    _, requests = transport

    _invoke(operation, parameters | {"token_cap": 20})

    assert "tokenCap" not in _query(requests[0])


def _sample_value(parameter: dict) -> Any:
    name = parameter["name"]
    if parameter["type"] == "boolean":
        return not parameter.get("default", False)
    if parameter["type"] == "select":
        return parameter["options"][-1]["value"]
    if parameter["type"] == "number":
        return {
            "timeout": 45,
            "max_age": 3600000,
            "token_cap": 20,
            "max_retries": 4,
            "num_results": 30,
        }[name]
    return {
        "url": "https://example.com/changed",
        "wait_for_selector": "main",
        "geo_code": "de",
        "screenshot": "top",
        "prompt": "Extract the heading.",
        "cookies": COOKIES,
        "query": "changed query",
        "country": "gb",
    }[name]


WIRE_NAMES = {
    "browser_rendering": "browserRendering",
    "warm_start": "warmStart",
    "block_resources": "blockResources",
    "wait_for_selector": "waitForSelector",
    "geo_code": "geoCode",
    "save_result": "saveResult",
    "max_age": "maxAge",
    "token_cap": "tokenCap",
    "max_retries": "maxRetries",
    "num_results": "numResults",
}


@pytest.mark.parametrize("operation", [name for name in TOOLS if name != "status"])
def test_every_schema_parameter_reaches_the_wire(transport, operation: str) -> None:
    _, requests = transport
    schema = yaml.safe_load((ROOT / f"tools/mrscraper_{operation}.yaml").read_text())
    values = {parameter["name"]: _sample_value(parameter) for parameter in schema["parameters"]}

    _invoke(operation, values)

    query = _query(requests[0])
    for name, value in values.items():
        expected = str(value).lower() if isinstance(value, bool) else str(value)
        if name == "browser_rendering":
            expected = "true"  # The sample selector (and HTML screenshot) force rendering.
        assert query[WIRE_NAMES.get(name, name)] == expected, name


def test_binary_responses_become_blob_messages(transport) -> None:
    configure, _ = transport
    png = {"content-type": "image/png"}
    configure(lambda request: httpx.Response(200, content=b"\x89PNG", headers=png))

    messages = _invoke("get_screenshot", {"url": URL})

    assert messages[0].type.value == "blob"
    assert messages[0].message.blob == b"\x89PNG"


def test_client_can_run_inside_an_existing_event_loop(transport) -> None:
    async def invoke() -> Any:
        parameters = PARAMETERS["web_search"]({"query": "example"})
        return MrscraperClient(TOKEN).invoke("web_search", parameters)

    assert asyncio.run(invoke()) == {"items": ["result"]}


def test_unknown_operations_are_rejected() -> None:
    with pytest.raises(ValueError, match="Unsupported"):
        MrscraperClient(TOKEN).invoke("account", {})


def _secret_forms(value: str) -> tuple[str, ...]:
    return (value, quote(value, safe=""), quote_plus(value))


# Minimal inputs for every tool, with cookies only where the tool accepts them.
SECRET_INPUTS = {
    "status": {},
    "scrape_html": {"url": URL, "cookies": COOKIES},
    "scrape_markdown": {"url": URL, "cookies": COOKIES},
    "get_screenshot": {"url": URL, "cookies": COOKIES},
    "scrape_brand": {"url": URL},
    "scrape_json": {"url": URL},
    "web_search": {"query": "example"},
}


@pytest.mark.parametrize("operation", list(TOOLS))
def test_transport_errors_redact_the_token_cookies_and_request_url(transport, operation) -> None:
    configure, requests = transport

    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(
            f"Request failed: {request.url}; query={request.url.query.decode()}; "
            f"auth={request.headers['authorization']}",
            request=request,
        )

    configure(fail)
    with pytest.raises(MrscraperAPIError) as error:
        _invoke(operation, SECRET_INPUTS[operation])

    message = str(error.value)
    assert message.startswith("MrScraper request failed: ConnectError: Request failed: [REDACTED]")
    sent = requests[0].url
    assert ("cookies" in sent.params) is (operation in COOKIE_TOOLS)
    secrets = (str(sent), sent.query.decode(), *_secret_forms(TOKEN), *_secret_forms(COOKIES))
    for value in filter(None, secrets):
        assert value not in message


@pytest.mark.parametrize("operation", COOKIE_TOOLS)
def test_invalid_urls_become_sanitized_api_errors(transport, operation) -> None:
    configure, requests = transport
    # Cookies have no length limit, so a very large value can make the URL too long for httpx.
    cookies = "cookie_name=" + "v" * 70_000

    with pytest.raises(MrscraperAPIError) as error:
        _invoke(operation, {"url": URL, "cookies": cookies})

    assert str(error.value) == "MrScraper request failed: InvalidURL: URL too long"
    assert error.value.__cause__ is None
    assert error.value.__suppress_context__
    assert requests == []

    def reject(request: httpx.Request) -> httpx.Response:
        cookie_value = request.url.params["cookies"]
        raise httpx.InvalidURL(f"Invalid URL {request.url}; cookies={cookie_value}")

    configure(reject)
    with pytest.raises(MrscraperAPIError) as error:
        _invoke(operation, {"url": URL, "cookies": COOKIES})

    assert str(error.value) == (
        "MrScraper request failed: InvalidURL: Invalid URL [REDACTED]; cookies=[REDACTED]"
    )


@pytest.mark.parametrize("level", [logging.INFO, logging.DEBUG])
@pytest.mark.parametrize("operation", COOKIE_TOOLS)
def test_request_logging_never_records_cookie_values(transport, caplog, operation, level) -> None:
    _, requests = transport
    # A host that logs at INFO or DEBUG; httpx logs every request URL at INFO.
    caplog.set_level(level)

    _invoke(operation, {"url": URL, "cookies": COOKIES})

    assert requests[0].url.params["cookies"] == COOKIES
    logged = caplog.text + "\n".join(record.getMessage() for record in caplog.records)
    for value in (str(requests[0].url), *_secret_forms(COOKIES)):
        assert value not in logged


@pytest.mark.parametrize("operation", COOKIE_TOOLS)
def test_http_error_bodies_redact_cookies_and_the_request_url(transport, operation) -> None:
    configure, requests = transport
    configure(
        lambda request: httpx.Response(
            500, text=f"failed: {request.url} cookies={request.url.params['cookies']}"
        )
    )

    with pytest.raises(MrscraperAPIError) as error:
        _invoke(operation, {"url": URL, "cookies": COOKIES})

    message = str(error.value)
    assert message == "MrScraper API returned HTTP 500. failed: [REDACTED] cookies=[REDACTED]"
    for value in (str(requests[0].url), *_secret_forms(COOKIES)):
        assert value not in message


@pytest.mark.parametrize("secret", [TOKEN, COOKIES])
def test_http_error_bodies_are_redacted_before_truncation(transport, secret: str) -> None:
    configure, _ = transport
    # The secret straddles the 500-character cut of the error detail.
    configure(lambda request: httpx.Response(502, text="x" * 495 + secret))

    with pytest.raises(MrscraperAPIError) as error:
        _invoke("scrape_html", {"url": URL, "cookies": COOKIES})

    assert str(error.value) == "MrScraper API returned HTTP 502. " + "x" * 495 + "[REDA"


@pytest.mark.parametrize("operation", list(TOOLS))
def test_http_error_bodies_are_redacted(transport, operation: str) -> None:
    configure, _ = transport
    configure(lambda request: httpx.Response(500, text=f"failed for {request.headers}"))
    parameters = {"query": "example"} if operation == "web_search" else {"url": URL}

    with pytest.raises(MrscraperAPIError) as error:
        _invoke(operation, {} if operation == "status" else parameters)

    assert "HTTP 500" in str(error.value)
    assert TOKEN not in str(error.value)
    assert quote_plus(TOKEN) not in str(error.value)


def test_provider_validates_with_status_and_reports_safe_auth_errors(transport) -> None:
    configure, requests = transport
    configure(lambda request: httpx.Response(200, json={"data": {"tokenLimit": 100}}))
    provider = MrscraperProvider()
    provider._validate_credentials({"api_token": TOKEN})
    assert requests[0].method == "GET"
    assert requests[0].url.path == "/api/v1/subscription-accounts"
    assert requests[0].extensions["timeout"]["read"] == 600

    configure(lambda request: httpx.Response(401, json={"error": TOKEN}))
    with pytest.raises(ToolProviderCredentialValidationError) as error:
        provider._validate_credentials({"api_token": TOKEN})
    assert "Unauthorized" in str(error.value)
    assert TOKEN not in str(error.value)
    with pytest.raises(ToolProviderCredentialValidationError, match="token is required"):
        provider._validate_credentials({})
    assert len(requests) == 2


PAGE_INVALID = [
    {"url": "file:///etc/hosts"},
    {"url": "example.com"},
    {"url": "http://[::1"},
    {"url": " "},
    {"timeout": 0},
    {"timeout": 331},
    {"timeout": 1.5},
    {"timeout": True},
    {"geo_code": "usa"},
    {"geo_code": 1},
    {"max_retries": -1},
    {"max_retries": 1.5},
    {"max_age": -1},
    {"max_age": 604800001},
    {"max_age": 1.5},
    {"max_age": True},
    {"wait_for_selector": "a" * 501},
    {"wait_for_selector": 3},
    {"token_cap": 0},
    {"token_cap": -1},
    {"token_cap": 1.5},
    {"token_cap": True},
    {"token_cap": "20"},
]
LOADING_INVALID = [
    {"browser_rendering": "maybe"},
    {"browser_rendering": 1},
    {"browser_rendering": ["true"]},
    {"browser_rendering": {"value": "true"}},
    {"warm_start": "yes"},
    {"block_resources": "false"},
]
COOKIES_INVALID = [{"cookies": 1}, {"cookies": True}, {"cookies": ["cookie_name=value"]}]


@pytest.mark.parametrize("operation", ["scrape_html", "scrape_markdown", "scrape_json"])
@pytest.mark.parametrize("options", [*PAGE_INVALID, *LOADING_INVALID])
def test_invalid_loading_input_is_rejected_before_http(transport, operation, options) -> None:
    _, requests = transport

    with pytest.raises(ParameterValidationError):
        _invoke(operation, {"url": URL} | options)

    assert requests == []


@pytest.mark.parametrize("options", PAGE_INVALID)
def test_invalid_screenshot_input_is_rejected_before_http(transport, options) -> None:
    _, requests = transport

    with pytest.raises(ParameterValidationError):
        _invoke("get_screenshot", {"url": URL} | options)

    assert requests == []


@pytest.mark.parametrize("options", COOKIES_INVALID)
@pytest.mark.parametrize("operation", COOKIE_TOOLS)
def test_invalid_cookies_are_rejected_before_http(transport, operation, options) -> None:
    _, requests = transport

    with pytest.raises(ParameterValidationError, match="cookies must be a string"):
        _invoke(operation, {"url": URL} | options)

    assert requests == []


@pytest.mark.parametrize("value", [0, -1, 1.5, True, False, "20", float("nan")])
def test_token_cap_errors_name_the_rule(transport, value) -> None:
    _, requests = transport

    with pytest.raises(ParameterValidationError, match="token_cap must be"):
        _invoke("scrape_markdown", {"url": URL, "token_cap": value})

    assert requests == []


@pytest.mark.parametrize(
    ("operation", "options"),
    [
        ("scrape_html", {"screenshot": "viewport"}),
        ("scrape_html", {"screenshot": "FULL"}),
        ("scrape_html", {"screenshot": "yes"}),
        ("scrape_html", {"screenshot": " true"}),
        ("scrape_html", {"screenshot": 1}),
        ("scrape_html", {"screenshot": 0}),
        ("scrape_html", {"screenshot": "99x800"}),
        ("scrape_html", {"screenshot": "1280x3841"}),
        ("scrape_html", {"screenshot": "1280x800-24"}),
        ("scrape_html", {"screenshot": "1280x800-301"}),
        ("scrape_json", {"screenshot": "full"}),
        ("scrape_json", {"html": "true"}),
        ("scrape_json", {"prompt": "   "}),
        ("scrape_json", {"prompt": 1}),
        ("scrape_brand", {"url": "ftp://example.com"}),
        ("scrape_brand", {"url": None}),
    ],
)
def test_invalid_service_input_is_rejected_before_http(transport, operation, options) -> None:
    _, requests = transport

    with pytest.raises(ParameterValidationError):
        _invoke(operation, {"url": URL} | options)

    assert requests == []


@pytest.mark.parametrize(
    "options",
    [
        {"query": " "},
        {"query": None},
        {"query": "x" * 1001},
        {"num_results": 9},
        {"num_results": 101},
        {"num_results": 10.5},
        {"num_results": True},
        {"country": 1},
        {"country": "usa"},
    ],
)
def test_invalid_search_input_is_rejected_before_http(transport, options) -> None:
    _, requests = transport

    with pytest.raises(ParameterValidationError):
        _invoke("web_search", {"query": "example"} | options)

    assert requests == []


def test_query_of_exactly_one_thousand_characters_is_accepted(transport) -> None:
    _, requests = transport
    query = "é" * 1000

    _invoke("web_search", {"query": query})

    assert parse_qs(urlsplit(str(requests[0].url)).query)["query"] == [query]
