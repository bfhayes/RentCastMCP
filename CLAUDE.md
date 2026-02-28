# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Install dependencies
uv sync

# Run the MCP server (stdio transport)
uv run rentcast-mcp

# Run tests (all 72)
uv run python -m pytest test_rentcast_server.py -v

# Run a single test class or test
uv run python -m pytest test_rentcast_server.py::TestSearchSaleListings -v
uv run python -m pytest test_rentcast_server.py::TestFmtPrice::test_integer -v

# CLI tool testing (bypasses MCP, calls tool functions directly)
uv run python cli.py search_sale_listings '{"zipCode": "95123", "minBedrooms": 4}'
uv run python cli.py get_property_value '{"address": "5500 Grand Lake Dr, San Antonio, TX, 78244"}'

# Lint
uv run ruff check src/
```

## Architecture

This is an MCP server (stdio transport, server name `rentcast-mcp`) that wraps the RentCast REST API (`https://api.rentcast.io/v1`) with 8 tools. The package uses `FastMCP` from the `mcp` SDK.

**Data flow**: MCP tool function → builds query params (with range conversion) → `RentCastClient` async HTTP call → Pydantic model validation → `_fmt_*` formatter → plain text string returned to caller.

### Module responsibilities

- **`config.py`** — `Config` class reads `RENTCAST_API_KEY` from env (required), validates on instantiation
- **`client.py`** — `RentCastClient` wraps `httpx.AsyncClient` with lazy init, per-session call counter, and error code mapping (401/404/429/5xx → `RentCastAPIError`)
- **`models.py`** — Pydantic v2 models for all API response shapes. All fields are `Optional` with `extra="allow"` to handle unknown API fields gracefully
- **`server.py`** — The MCP server instance, all 8 `@mcp.tool()` functions, `_fmt_*` formatters, and `_build_range_param` helper. This is the largest file (~1100 lines)
- **`__init__.py`** — Exports `main` and `mcp` for the `rentcast-mcp` entry point

### Key patterns

- **Range parameters**: `_build_range_param(min_val, max_val)` converts `minBedrooms=4, maxBedrooms=6` → `"4-6"` for the API's string-based range format. Used for bedrooms, bathrooms, price, sqft, lotSize, yearBuilt.
- **Lazy client singleton**: `_get_client()` creates `RentCastClient` on first tool call, not at import time, so missing API key doesn't crash the server until a tool is actually invoked.
- **Every tool returns a string**: Tools never raise exceptions to the MCP caller. Errors are caught and returned as `"Error: <message>"`. Every response ends with an API status line showing call count.
- **Output formatting**: `_fmt_price` → `$1,234,567`, `_fmt_sqft` → `2,384 sqft`, `_fmt_lot_size` → includes acres when >10K sqft, `_fmt_price_per_sqft` → computed ratio. Descriptions truncated to 500 chars in list views. Total output capped at 60K chars.
- **Rate limit tracking**: `RentCastClient` increments `_call_count` on every request. Warns when <10 calls remain of the free tier limit (50/month).

### Tests

`test_rentcast_server.py` — 72 tests using `pytest-asyncio` (auto mode). All API calls are mocked by patching `RentCastClient` methods. Tests cover: formatting helpers, Pydantic model parsing, tool registration (count + names), and every tool's success/error/edge-case paths.

## Environment

- `RENTCAST_API_KEY` (required) — API key from https://app.rentcast.io/
- `MCP_TRANSPORT` — `stdio` (default) or `streamable-http`
