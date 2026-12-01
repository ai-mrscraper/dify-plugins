from pathlib import Path

import pytest
import yaml
from dify_plugin import Tool
from dify_plugin.core.utils.class_loader import load_single_subclass_from_source
from dify_plugin.entities.tool import ToolParameter

ROOT = Path(__file__).parents[1]

# The standard service reference: tool description, then parameters in order.
SERVICE_DESCRIPTIONS = {
    "status": "Return the raw account status API response without summarizing, redacting body "
    "fields, or adding calculated fields.",
    "scrape_html": "Retrieve the raw HTML of a page. Browser rendering is optional.",
    "scrape_markdown": "Retrieve a page as clean Markdown. Browser rendering is optional.",
    "get_screenshot": "Capture a base64 PNG screenshot of the full page, the first viewport, or a "
    "custom viewport. Browser rendering is always enabled.",
    "scrape_brand": "Extract a website's colors, typography, logos, and social links as JSON.",
    "scrape_json": "Extract structured JSON from a page using a natural-language prompt.",
    "web_search": "Search the web and return ranked results with titles, URLs, descriptions, "
    "and sources.",
}
PARAMETER_DESCRIPTIONS = {
    "url": "Absolute HTTP or HTTPS URL of the page to process.",
    "prompt": "Describe the data shape you want back (e.g. fields like title, price, rating). "
    "This prompt only parses the scraped content. It cannot instruct the scraper flow itself.",
    "html": "Whether to include the page HTML in the response.",
    "browser_rendering": "Whether to load the page in a browser: true enables it, false disables "
    "it unless required. Omit to try without a browser first and switch automatically if blocked. "
    "waitForSelector forces true.",
    "timeout": "Maximum seconds to wait for the page to fully load before the request times out. "
    "Increase for slow or complex pages.",
    "warm_start": "Warm up session before going directly to the target URL.",
    "block_resources": "Block images, fonts, and stylesheets from loading. Speeds up scraping and "
    "reduces bandwidth usage.",
    "wait_for_selector": "Pause until a specific CSS selector or text appears on the page. Useful "
    "for content that loads asynchronously after the initial page load. Requires a rendered page. "
    "Setting this parameter automatically forces browserRendering to true.",
    "geo_code": "Two-letter country code to load the page from, sent in lowercase.",
    "max_age": "Return a cached result of the same request when it is newer than the selected "
    "age. Set to 0 to always fetch fresh results. A cached result costs the same tokens as the "
    "original scrape.",
    "max_retries": "Maximum number of retries, as a non-negative integer. Omit this parameter for "
    "no limit.",
    "token_cap": "Maximum total tokens the scrape and its retries can use. Automatic retries are "
    "bounded by this cap, so the total tokens for a single run stay at or below the value you "
    "set. Omit for no limit.",
    "cookies": "Cookies to send to the target site, as name=value pairs separated by semicolons "
    "(URL-encoded), for pages behind a login session. The gateway sends them as the Cookie header "
    "and never forwards the parameter itself. A standard Cookie request header works too; this "
    "parameter wins when both are sent. Requests with cookies skip the result cache.",
    "query": "Search query text, trimmed before sending, containing 1 to 1000 characters.",
    "country": "Two-letter country code to search from, sent in lowercase.",
    "num_results": "Number of search results to request, as an integer from 10 to 100. Fewer "
    "results may be returned.",
}
SCREENSHOT_DESCRIPTIONS = {
    "get_screenshot": "full (default) captures the entire scroll height, top captures the first "
    "viewport, or a custom size WIDTHxHEIGHT with optional -ZOOM, e.g. 1280x800 or "
    "1920x1080-75. Width/height 100 to 3840, zoom 25 to 300.",
    "scrape_html": "Capture a screenshot too (forces browser rendering). Set to true to include a "
    "screenshot, or false (default) for none.",
    "scrape_json": "Whether to include a base64 screenshot in the response.",
}
LOADING = ["browser_rendering", "timeout", "warm_start", "block_resources", "wait_for_selector"]
CACHE = ["geo_code", "max_age", "max_retries"]
SERVICE_PARAMETERS = {
    "status": [],
    "scrape_html": ["url", *LOADING, *CACHE, "screenshot", "token_cap", "cookies"],
    "scrape_markdown": ["url", *LOADING, *CACHE, "token_cap", "cookies"],
    "get_screenshot": [
        "url",
        "screenshot",
        "timeout",
        "wait_for_selector",
        *CACHE,
        "token_cap",
        "cookies",
    ],
    "scrape_brand": ["url"],
    "scrape_json": ["url", "prompt", "html", *LOADING, *CACHE, "screenshot", "token_cap"],
    "web_search": ["query", "country", "num_results"],
}
# Inputs without a default are omitted from the request unless set.
OMITTED = {
    "url",
    "query",
    "wait_for_selector",
    "geo_code",
    "max_retries",
    "token_cap",
    "cookies",
    "country",
}
OMITTED_BY_SERVICE: dict[str, set[str]] = {}
DEFAULTS = {
    "prompt": "Extract all data as complete as possible.",
    "html": True,
    "browser_rendering": "auto",
    "timeout": 300,
    "warm_start": False,
    "block_resources": False,
    "max_age": 0,
    "num_results": 10,
}
CLASS_NAMES = {
    "status": "MrscraperStatusTool",
    "scrape_html": "MrscraperScrapeHtmlTool",
    "scrape_markdown": "MrscraperScrapeMarkdownTool",
    "get_screenshot": "MrscraperGetScreenshotTool",
    "scrape_brand": "MrscraperScrapeBrandTool",
    "scrape_json": "MrscraperScrapeJsonTool",
    "web_search": "MrscraperWebSearchTool",
}


def _schema(operation: str) -> dict:
    return yaml.safe_load((ROOT / f"tools/mrscraper_{operation}.yaml").read_text())


def test_provider_registers_exactly_the_seven_services_in_order() -> None:
    provider = yaml.safe_load((ROOT / "provider/mrscraper.yaml").read_text())

    assert provider["tools"] == [f"tools/mrscraper_{name}.yaml" for name in SERVICE_DESCRIPTIONS]
    assert {path.stem for path in (ROOT / "tools").glob("*.yaml")} == {
        f"mrscraper_{name}" for name in SERVICE_DESCRIPTIONS
    }
    assert {path.stem for path in (ROOT / "tools").glob("*.py")} == {
        f"mrscraper_{name}" for name in SERVICE_DESCRIPTIONS
    }


def test_provider_credential_uses_the_standard_token_text() -> None:
    provider = yaml.safe_load((ROOT / "provider/mrscraper.yaml").read_text())
    credential = provider["credentials_for_provider"]["api_token"]

    assert (credential["type"], credential["required"]) == ("secret-input", True)
    assert credential["label"]["en_US"] == "API Token"
    assert credential["help"]["en_US"] == "API key used to authenticate the request."


@pytest.mark.parametrize("operation", list(SERVICE_DESCRIPTIONS))
def test_tool_schema_matches_the_standard_reference(operation: str) -> None:
    schema = _schema(operation)
    name = f"mrscraper_{operation}"

    assert schema["identity"]["name"] == name
    assert schema["extra"]["python"]["source"] == f"tools/{name}.py"
    assert schema["description"]["llm"] == SERVICE_DESCRIPTIONS[operation]
    assert schema["description"]["human"]["en_US"] == SERVICE_DESCRIPTIONS[operation]
    parameters = schema["parameters"]
    assert [parameter["name"] for parameter in parameters] == SERVICE_PARAMETERS[operation]
    for parameter in parameters:
        ToolParameter.model_validate(parameter)
        expected = (
            SCREENSHOT_DESCRIPTIONS[operation]
            if parameter["name"] == "screenshot"
            else PARAMETER_DESCRIPTIONS[parameter["name"]]
        )
        assert parameter["llm_description"] == expected
        assert parameter["human_description"]["en_US"] == expected
        assert parameter["form"] == "llm"
        assert parameter["required"] is (parameter["name"] in {"url", "query"})


@pytest.mark.parametrize("operation", list(SERVICE_DESCRIPTIONS))
def test_schema_defaults_and_types_follow_the_reference(operation: str) -> None:
    parameters = {parameter["name"]: parameter for parameter in _schema(operation)["parameters"]}

    for name, parameter in parameters.items():
        if name in OMITTED | OMITTED_BY_SERVICE.get(operation, set()):
            assert "default" not in parameter, name
        elif name == "screenshot":
            continue
        else:
            assert parameter["default"] == DEFAULTS[name], name
        if isinstance(DEFAULTS.get(name), bool):
            assert parameter["type"] == "boolean"
    if "browser_rendering" in parameters:
        rendering = parameters["browser_rendering"]
        assert rendering["type"] == "select"
        assert [option["value"] for option in rendering["options"]] == ["auto", "true", "false"]
        assert [option["label"]["en_US"] for option in rendering["options"]] == [
            "Auto",
            "True",
            "False",
        ]
    bounds = {"timeout": (1, 330), "max_age": (0, 604800000), "num_results": (10, 100)}
    for name, (minimum, maximum) in bounds.items():
        if name in parameters:
            parameter = parameters[name]
            assert (parameter["type"], parameter["min"], parameter["max"]) == (
                "number",
                minimum,
                maximum,
            )
            assert parameter["precision"] == 0
    if "max_retries" in parameters:
        assert (parameters["max_retries"]["min"], parameters["max_retries"]["precision"]) == (0, 0)
        assert "max" not in parameters["max_retries"]
    if "token_cap" in parameters:
        token_cap = parameters["token_cap"]
        assert (token_cap["type"], token_cap["min"], token_cap["precision"]) == ("number", 1, 0)
        assert token_cap["label"]["en_US"] == "Token Cap"
        assert "max" not in token_cap
    if "cookies" in parameters:
        assert parameters["cookies"]["type"] == "string"
        assert parameters["cookies"]["label"]["en_US"] == "Cookies"
        # Cookies are always the last input.
        assert list(parameters)[-1] == "cookies"


def test_token_cap_and_cookies_are_offered_only_where_the_reference_lists_them() -> None:
    offered = {
        operation: {parameter["name"] for parameter in _schema(operation)["parameters"]}
        for operation in SERVICE_DESCRIPTIONS
    }

    assert {name for name, names in offered.items() if "token_cap" in names} == {
        "scrape_html",
        "scrape_markdown",
        "get_screenshot",
        "scrape_json",
    }
    assert {name for name, names in offered.items() if "cookies" in names} == {
        "scrape_html",
        "scrape_markdown",
        "get_screenshot",
    }


def test_screenshot_parameter_forms_differ_by_service() -> None:
    capture = {p["name"]: p for p in _schema("scrape_html")["parameters"]}
    extraction = {p["name"]: p for p in _schema("scrape_json")["parameters"]}
    area = {p["name"]: p for p in _schema("get_screenshot")["parameters"]}

    assert capture["screenshot"]["type"] == "boolean"
    assert capture["screenshot"]["default"] is False
    assert extraction["screenshot"]["type"] == "boolean"
    assert extraction["screenshot"]["default"] is False
    assert area["screenshot"]["type"] == "string"
    assert area["screenshot"]["default"] == "full"
    # Get screenshot always sends html=false, markdown=false, and browserRendering=true.
    assert set(area).isdisjoint({"browser_rendering", "html", "markdown"})


def test_removed_options_are_not_offered() -> None:
    removed = {"super", "wait_until", "proxy_country", "proxy", "return_cookie", "markdown"}
    removed |= {"save_result", "action"}
    for operation in SERVICE_DESCRIPTIONS:
        names = {parameter["name"] for parameter in _schema(operation)["parameters"]}
        assert names.isdisjoint(removed), operation
    assert "html" not in {p["name"] for p in _schema("scrape_markdown")["parameters"]}


@pytest.mark.parametrize("operation", list(SERVICE_DESCRIPTIONS))
def test_each_registered_source_loads_a_single_tool_subclass(operation: str) -> None:
    tool_class = load_single_subclass_from_source(
        module_name=f"test_mrscraper_{operation}",
        script_path=str(ROOT / f"tools/mrscraper_{operation}.py"),
        parent_type=Tool,
    )
    assert tool_class.__name__ == CLASS_NAMES[operation]


def test_manifest_and_project_versions_match_and_network_domains_are_minimal() -> None:
    manifest = yaml.safe_load((ROOT / "manifest.yaml").read_text())
    pyproject = (ROOT / "pyproject.toml").read_text()

    assert manifest["version"] == "0.5.0"
    assert f'version = "{manifest["version"]}"' in pyproject
    assert manifest["network"]["domains"] == ["api.app.mrscraper.com", "api.mrscraper.com"]
    assert manifest["repo"] == (
        "https://github.com/ai-mrscraper/dify-plugins/tree/release-v0.5.0-source/mrscraper"
    )
