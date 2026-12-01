# MrScraper for Dify

Use MrScraper in Dify Agents, Chatflows, and Workflows through seven tools: **Status**, **Scrape HTML**, **Scrape Markdown**, **Get screenshot**, **Scrape brand**, **Scrape JSON**, and **Web search**. The plugin calls the MrScraper HTTPS API directly with `httpx`. Descriptions, parameter meanings, and defaults follow the [MrScraper API reference](https://docs.mrscraper.com/docs/api/overview) shared by the MrScraper CLI, SDKs, and integrations.

[Plugin source](https://github.com/ai-mrscraper/dify-plugins/tree/release-v0.5.0-source/mrscraper) · [Development guide](https://github.com/ai-mrscraper/dify-plugins/blob/release-v0.5.0-source/mrscraper/GUIDE.md) · [Privacy](PRIVACY.md)

## Setup

1. Create or copy an API token in the [MrScraper app](https://app.mrscraper.com/api-tokens).
2. Install the plugin in Dify 1.17.0 or later.
3. Open the MrScraper provider credentials and enter the token under **API Token**.
4. Add one of the seven tools to your Agent or Workflow.

The provider validates the credential with the Status tool. Dify supplies this one provider-level credential at runtime; the API token is never a tool parameter. Every request sends it in the `Authorization: Bearer` and `x-api-token` headers.

Your Dify deployment must allow outbound HTTPS connections to `api.mrscraper.com` and `api.app.mrscraper.com`.

## Tools

| Tool | Tool ID | Description |
| --- | --- | --- |
| [Status](#status) | `mrscraper_status` | Return the raw account status API response without summarizing, redacting body fields, or adding calculated fields. |
| [Scrape HTML](#scrape-html) | `mrscraper_scrape_html` | Retrieve the raw HTML of a page. Browser rendering is optional. |
| [Scrape Markdown](#scrape-markdown) | `mrscraper_scrape_markdown` | Retrieve a page as clean Markdown. Browser rendering is optional. |
| [Get screenshot](#get-screenshot) | `mrscraper_get_screenshot` | Capture a base64 PNG screenshot of the full page, the first viewport, or a custom viewport. Browser rendering is always enabled. |
| [Scrape brand](#scrape-brand) | `mrscraper_scrape_brand` | Extract a website's colors, typography, logos, and social links as JSON. |
| [Scrape JSON](#scrape-json) | `mrscraper_scrape_json` | Extract structured JSON from a page using a natural-language prompt. |
| [Web search](#web-search) | `mrscraper_web_search` | Search the web and return ranked results with titles, URLs, descriptions, and sources. |

## Shared parameters

HTML, Markdown, screenshots, and JSON extraction share `url`, `timeout`, `wait_for_selector`, `geo_code`, `max_age`, `max_retries`, and `token_cap`. Defaults are a 300-second timeout (up to 330) and a `max_age` of 0 milliseconds, which always scrapes fresh; `max_age` accepts up to 604800000 (7 days). Leave `geo_code`, `max_retries`, and `token_cap` empty to omit them, so the API loads the page from the United States with no retry or token limit; a `token_cap` must be a whole number of at least 1. HTML, Markdown, and screenshots also accept `cookies`, which is trimmed, omitted when empty, and always sent as the last query field; requests with cookies skip the result cache. These tools always send `saveResult=true`, so their results are saved to the MrScraper dashboard.

HTML, Markdown, and JSON extraction also accept `browser_rendering`, `warm_start`, and `block_resources`. `browser_rendering` is a select: `auto` (the default) leaves it out so the API loads the page without a browser first and switches to one if the request is blocked, `true` enables the browser, and `false` disables it unless required. Setting `wait_for_selector` always sends `browserRendering=true`, even when `false` is selected, because a selector needs a rendered page. Screenshots always render in a browser: Get screenshot sends `browserRendering=true`, and so does Scrape HTML when `screenshot` is `true`.

Each tool adds its documented fixed request fields automatically: `html=true` and `markdown=false` for Scrape HTML; `markdown=true`, `html=false`, and `screenshot=false` for Scrape Markdown; `html=false`, `markdown=false`, and `browserRendering=true` after the area for Get screenshot; `saveResult=true` for the page tools; `action=brand-scraping` and `bundle=none` for Scrape brand; `agent=general` for Scrape JSON; and `action=websearch` for Web search.

Leave an optional input empty to use its default. Country codes are sent in lowercase.

## Status

Return the raw account status API response without summarizing, redacting body fields, or adding calculated fields.

This tool takes no parameters. Authentication comes from the provider credential. The HTTP deadline is fixed at 600 seconds.

The API body contains `message` and `data`. Account details remain nested in `data`, including `subscriptionItem` and `scraperAllowance`. The plugin returns this body unchanged as a JSON message.

```json
{
  "message": "Example response",
  "data": {
    "id": "ACCOUNT_ID",
    "tokenLimit": 100000,
    "tokenUsage": 2500,
    "stripeStatus": "active",
    "user": {
      "name": "Example user",
      "email": "user@example.com",
      "isVerified": true
    },
    "subscriptionItem": {
      "name": "Example plan",
      "tokenLimit": 100000
    },
    "scraperAllowance": {
      "remaining": 97500,
      "plans": [
        {
          "remaining": 97500
        }
      ]
    }
  }
}
```

## Scrape HTML

Retrieve the raw HTML of a page. Browser rendering is optional.

| Parameter | HTTP field | Type | Default | Description |
| --- | --- | --- | --- | --- |
| `url` | `url` | string | Required | Absolute HTTP or HTTPS URL of the page to process. |
| `browser_rendering` | `browserRendering` | select: `auto`, `true`, `false` | `auto` (omitted) | Whether to load the page in a browser: true enables it, false disables it unless required. Omit to try without a browser first and switch automatically if blocked. waitForSelector forces true. |
| `timeout` | `timeout` | integer | `300` | Maximum seconds to wait for the page to fully load before the request times out. Increase for slow or complex pages. |
| `warm_start` | `warmStart` | boolean | `false` | Warm up session before going directly to the target URL. |
| `block_resources` | `blockResources` | boolean | `false` | Block images, fonts, and stylesheets from loading. Speeds up scraping and reduces bandwidth usage. |
| `wait_for_selector` | `waitForSelector` | string | Omitted | Pause until a specific CSS selector or text appears on the page. Useful for content that loads asynchronously after the initial page load. Requires a rendered page. Setting this parameter automatically forces browserRendering to true. |
| `geo_code` | `geoCode` | string | Omitted | Two-letter country code to load the page from, sent in lowercase. |
| `max_age` | `maxAge` | integer | `0` | Return a cached result of the same request when it is newer than the selected age. Set to 0 to always fetch fresh results. A cached result costs the same tokens as the original scrape. |
| `max_retries` | `maxRetries` | integer | Omitted | Maximum number of retries, as a non-negative integer. Omit this parameter for no limit. |
| `screenshot` | `screenshot` | boolean | `false` | Capture a screenshot too (forces browser rendering). Set to true to include a screenshot, or false (default) for none. |
| `token_cap` | `tokenCap` | integer | Omitted | Maximum total tokens the scrape and its retries can use. Automatic retries are bounded by this cap, so the total tokens for a single run stay at or below the value you set. Omit for no limit. |
| `cookies` | `cookies` | string | Omitted | Cookies to send to the target site, as name=value pairs separated by semicolons (URL-encoded), for pages behind a login session. The gateway sends them as the Cookie header and never forwards the parameter itself. A standard Cookie request header works too; this parameter wins when both are sent. Requests with cookies skip the result cache. |

The plugin sends `html=true` and `markdown=false`. `screenshot` defaults to `false`; setting it to `true` also sends `browserRendering=true`, whatever `browser_rendering` is set to, and the API returns JSON with `html` and `screenshot`. `token_cap` and `cookies` are sent only when set.

Example input:

```json
{
  "url": "https://example.com",
  "browser_rendering": "true",
  "warm_start": true,
  "wait_for_selector": "body",
  "timeout": 120,
  "token_cap": 20,
  "cookies": "cookie_name=value"
}
```

The response body is HTML text, returned as a text message. With a screenshot, the API returns JSON containing `html` and a base64 `screenshot`:

```json
{
  "html": "<html>...</html>",
  "screenshot": "BASE64_IMAGE_DATA"
}
```

## Scrape Markdown

Retrieve a page as clean Markdown. Browser rendering is optional.

| Parameter | HTTP field | Type | Default | Description |
| --- | --- | --- | --- | --- |
| `url` | `url` | string | Required | Absolute HTTP or HTTPS URL of the page to process. |
| `browser_rendering` | `browserRendering` | select: `auto`, `true`, `false` | `auto` (omitted) | Whether to load the page in a browser: true enables it, false disables it unless required. Omit to try without a browser first and switch automatically if blocked. waitForSelector forces true. |
| `timeout` | `timeout` | integer | `300` | Maximum seconds to wait for the page to fully load before the request times out. Increase for slow or complex pages. |
| `warm_start` | `warmStart` | boolean | `false` | Warm up session before going directly to the target URL. |
| `block_resources` | `blockResources` | boolean | `false` | Block images, fonts, and stylesheets from loading. Speeds up scraping and reduces bandwidth usage. |
| `wait_for_selector` | `waitForSelector` | string | Omitted | Pause until a specific CSS selector or text appears on the page. Useful for content that loads asynchronously after the initial page load. Requires a rendered page. Setting this parameter automatically forces browserRendering to true. |
| `geo_code` | `geoCode` | string | Omitted | Two-letter country code to load the page from, sent in lowercase. |
| `max_age` | `maxAge` | integer | `0` | Return a cached result of the same request when it is newer than the selected age. Set to 0 to always fetch fresh results. A cached result costs the same tokens as the original scrape. |
| `max_retries` | `maxRetries` | integer | Omitted | Maximum number of retries, as a non-negative integer. Omit this parameter for no limit. |
| `token_cap` | `tokenCap` | integer | Omitted | Maximum total tokens the scrape and its retries can use. Automatic retries are bounded by this cap, so the total tokens for a single run stay at or below the value you set. Omit for no limit. |
| `cookies` | `cookies` | string | Omitted | Cookies to send to the target site, as name=value pairs separated by semicolons (URL-encoded), for pages behind a login session. The gateway sends them as the Cookie header and never forwards the parameter itself. A standard Cookie request header works too; this parameter wins when both are sent. Requests with cookies skip the result cache. |

The plugin sends `markdown=true`, `html=false`, and `screenshot=false`. `token_cap` and `cookies` are sent only when set.

Example input:

```json
{
  "url": "https://example.com",
  "warm_start": true,
  "max_age": 86400000,
  "token_cap": 20,
  "cookies": "cookie_name=value"
}
```

The response body is Markdown text, returned as a text message.

## Get screenshot

Capture a base64 PNG screenshot of the full page, the first viewport, or a custom viewport. Browser rendering is always enabled.

| Parameter | HTTP field | Type | Default | Description |
| --- | --- | --- | --- | --- |
| `url` | `url` | string | Required | Absolute HTTP or HTTPS URL of the page to process. |
| `screenshot` | `screenshot` | string | `"full"` | full (default) captures the entire scroll height, top captures the first viewport, or a custom size WIDTHxHEIGHT with optional -ZOOM, e.g. 1280x800 or 1920x1080-75. Width/height 100 to 3840, zoom 25 to 300. |
| `timeout` | `timeout` | integer | `300` | Maximum seconds to wait for the page to fully load before the request times out. Increase for slow or complex pages. |
| `wait_for_selector` | `waitForSelector` | string | Omitted | Pause until a specific CSS selector or text appears on the page. Useful for content that loads asynchronously after the initial page load. Requires a rendered page. Setting this parameter automatically forces browserRendering to true. |
| `geo_code` | `geoCode` | string | Omitted | Two-letter country code to load the page from, sent in lowercase. |
| `max_age` | `maxAge` | integer | `0` | Return a cached result of the same request when it is newer than the selected age. Set to 0 to always fetch fresh results. A cached result costs the same tokens as the original scrape. |
| `max_retries` | `maxRetries` | integer | Omitted | Maximum number of retries, as a non-negative integer. Omit this parameter for no limit. |
| `token_cap` | `tokenCap` | integer | Omitted | Maximum total tokens the scrape and its retries can use. Automatic retries are bounded by this cap, so the total tokens for a single run stay at or below the value you set. Omit for no limit. |
| `cookies` | `cookies` | string | Omitted | Cookies to send to the target site, as name=value pairs separated by semicolons (URL-encoded), for pages behind a login session. The gateway sends them as the Cookie header and never forwards the parameter itself. A standard Cookie request header works too; this parameter wins when both are sent. Requests with cookies skip the result cache. |

The plugin sends the `screenshot` area followed by `html=false`, `markdown=false`, and `browserRendering=true`; the outputs and browser rendering are not inputs. `screenshot` defaults to `full` and also accepts `top` or a `WIDTHxHEIGHT[-ZOOM]` viewport; any other value, including `false`, is rejected before a request is made. `token_cap` and `cookies` are sent only when set.

Example input:

```json
{
  "url": "https://example.com",
  "screenshot": "top",
  "timeout": 120,
  "token_cap": 20,
  "cookies": "cookie_name=value"
}
```

The response body is JSON containing a base64 PNG screenshot and the page HTML, which the API includes even though `html=false` is sent.

```json
{
  "html": "<html>...</html>",
  "screenshot": "BASE64_PNG_DATA"
}
```

## Scrape brand

Extract a website's colors, typography, logos, and social links as JSON.

| Parameter | HTTP field | Type | Default | Description |
| --- | --- | --- | --- | --- |
| `url` | `url` | string | Required | Absolute HTTP or HTTPS URL of the page to process. |

The plugin sends `action=brand-scraping`, `url`, and `bundle=none`. Page controls are not accepted. The HTTP deadline is fixed at 120 seconds.

Example input:

```json
{
  "url": "https://example.com"
}
```

The API body contains `message` and a `data` object with `job_id`, `status`, `url`, `final_url`, `brand`, and `error`.

```json
{
  "data": {
    "job_id": "JOB_ID",
    "status": "succeeded",
    "url": "https://example.com",
    "final_url": "https://example.com",
    "brand": {
      "name": "Example brand",
      "colors": {
        "background": "#ffffff",
        "text": "#222222"
      },
      "typography": {
        "body": {
          "font_family": "Example font"
        }
      }
    },
    "error": null,
    "bundle_url": null
  },
  "message": "Example response"
}
```

## Scrape JSON

Extract structured JSON from a page using a natural-language prompt.

| Parameter | HTTP field | Type | Default | Description |
| --- | --- | --- | --- | --- |
| `url` | `url` | string | Required | Absolute HTTP or HTTPS URL of the page to process. |
| `prompt` | `prompt` | string | `"Extract all data as complete as possible."` | Describe the data shape you want back (e.g. fields like title, price, rating). This prompt only parses the scraped content. It cannot instruct the scraper flow itself. |
| `html` | `html` | boolean | `true` | Whether to include the page HTML in the response. |
| `browser_rendering` | `browserRendering` | select: `auto`, `true`, `false` | `auto` (omitted) | Whether to load the page in a browser: true enables it, false disables it unless required. Omit to try without a browser first and switch automatically if blocked. waitForSelector forces true. |
| `timeout` | `timeout` | integer | `300` | Maximum seconds to wait for the page to fully load before the request times out. Increase for slow or complex pages. |
| `warm_start` | `warmStart` | boolean | `false` | Warm up session before going directly to the target URL. |
| `block_resources` | `blockResources` | boolean | `false` | Block images, fonts, and stylesheets from loading. Speeds up scraping and reduces bandwidth usage. |
| `wait_for_selector` | `waitForSelector` | string | Omitted | Pause until a specific CSS selector or text appears on the page. Useful for content that loads asynchronously after the initial page load. Requires a rendered page. Setting this parameter automatically forces browserRendering to true. |
| `geo_code` | `geoCode` | string | Omitted | Two-letter country code to load the page from, sent in lowercase. |
| `max_age` | `maxAge` | integer | `0` | Return a cached result of the same request when it is newer than the selected age. Set to 0 to always fetch fresh results. A cached result costs the same tokens as the original scrape. |
| `max_retries` | `maxRetries` | integer | Omitted | Maximum number of retries, as a non-negative integer. Omit this parameter for no limit. |
| `screenshot` | `screenshot` | boolean | `false` | Whether to include a base64 screenshot in the response. |
| `token_cap` | `tokenCap` | integer | Omitted | Maximum total tokens the scrape and its retries can use. Automatic retries are bounded by this cap, so the total tokens for a single run stay at or below the value you set. Omit for no limit. |

The plugin sends `agent=general`. `token_cap` is sent only when set, and the `screenshot` input does not change browser rendering. When the encoded `GET` URL would exceed 8,000 characters, the plugin sends `POST` instead, moving `url`, `prompt`, and `agent` to a JSON body; every other field stays in the query string.

Example input:

```json
{
  "url": "https://example.com",
  "prompt": "Extract the first 2 items with title and price. Json Schema: {\"type\":\"array\",\"items\":{\"type\":\"object\",\"properties\":{\"title\":{\"type\":\"string\"},\"price\":{\"type\":\"string\"}},\"required\":[\"title\",\"price\"]}}",
  "browser_rendering": "true",
  "token_cap": 20
}
```

Extraction results are in the body's `data` field and follow the requested schema. Response metadata includes `thread_id`, `token_usage`, `status`, `error`, `runtime`, and `cookies`. `html` contains the page HTML unless disabled; `markdown` and `screenshot` can be empty strings.

```json
{
  "success": true,
  "data": [
    {
      "title": "Example item",
      "price": "10.00"
    }
  ],
  "thread_id": "THREAD_ID",
  "token_usage": 1,
  "html": "<html>...</html>",
  "markdown": "",
  "screenshot": "",
  "status": "Results ready",
  "error": "",
  "runtime": 1.23,
  "cookies": []
}
```

## Web search

Search the web and return ranked results with titles, URLs, descriptions, and sources.

| Parameter | HTTP field | Type | Default | Description |
| --- | --- | --- | --- | --- |
| `query` | `query` | string | Required | Search query text, trimmed before sending, containing 1 to 1000 characters. |
| `country` | `country` | string | Omitted | Two-letter country code to search from, sent in lowercase. |
| `num_results` | `numResults` | integer | `10` | Number of search results to request, as an integer from 10 to 100. Fewer results may be returned. |

The plugin sends `action=websearch`. `country` is omitted unless set, so the API searches from the United States. The HTTP deadline is fixed at 120 seconds.

Example input:

```json
{
  "query": "site:example.com documentation",
  "country": "id",
  "num_results": 20
}
```

The API body contains `success`, `message`, a `data` array, and `tokenUsage`. Each result includes `rank`, `title`, `url`, `description`, and `source`.

```json
{
  "success": true,
  "message": "Example response",
  "data": [
    {
      "rank": 1,
      "title": "Example result",
      "url": "https://example.com",
      "description": "Example result description.",
      "source": "example.com"
    }
  ],
  "tokenUsage": 1
}
```

Response examples show selected keys and types observed in live API responses. Values are placeholders; page content, base64 images, and arrays are abbreviated. Actual responses may contain additional fields.

## Outputs and timeouts

JSON objects and arrays from the API become Dify JSON messages, HTML, Markdown, and other text become unchanged text messages, and binary responses become blob messages. HTTP status codes and response headers are not returned as workflow content.

Page tools (HTML, Markdown, screenshot, and JSON) allow `timeout` plus 30 seconds for the HTTP request, up to 360 seconds. Scrape brand and Web search use 120 seconds; Status uses 600 seconds. The plugin's maximum request timeout is 660 seconds; Dify, reverse proxies, and infrastructure may impose shorter limits. Live page and search calls consume MrScraper account quota.

## Privacy and support

Review [PRIVACY.md](PRIVACY.md) for the data sent to MrScraper, including URLs, queries, prompts, and cookies. Use content and cookies you are authorized to access and process.

In Dify Agent apps, `cookies` is a model-filled tool input: the model writes the value into its tool call, so the cookies are produced by and visible to your model provider and may appear in Dify's execution history. Use short-lived or least-privilege cookies.

For plugin development, see the [source](https://github.com/ai-mrscraper/dify-plugins/tree/release-v0.5.0-source/mrscraper) and [GUIDE.md](https://github.com/ai-mrscraper/dify-plugins/blob/release-v0.5.0-source/mrscraper/GUIDE.md). Contact `support@mrscraper.com` for support.
