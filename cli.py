#!/usr/bin/env python3
"""CLI wrapper for direct RentCast MCP tool invocation.

Usage:
    python cli.py <tool_name> '<json_params>'

Examples:
    python cli.py search_sale_listings '{"zipCode": "95123", "minBedrooms": 4, "maxPrice": 2100000}'
    python cli.py get_property_value '{"address": "5500 Grand Lake Dr, San Antonio, TX, 78244"}'
    python cli.py get_listing_details '{"listing_id": "abc123"}'
    python cli.py get_property_record '{"address": "123 Main St, Austin, TX 78701"}'
    python cli.py get_rent_estimate '{"address": "123 Main St, Austin, TX 78701"}'
    python cli.py get_market_stats '{"zipCode": "78701"}'
    python cli.py compare_listings '{"listing_ids": ["id1", "id2", "id3"]}'
    python cli.py search_recent_sales '{"zipCode": "95123", "minBedrooms": 3}'
"""

from __future__ import annotations

import asyncio
import json
import sys

from dotenv import load_dotenv

load_dotenv()


AVAILABLE_TOOLS = {
    "search_sale_listings": "Search for homes currently for sale",
    "get_listing_details": "Get full details for a listing by ID",
    "get_property_record": "Get property records with tax/owner/sale history",
    "get_property_value": "Get automated value estimate with comparables",
    "get_rent_estimate": "Get rental value estimate for investment analysis",
    "get_market_stats": "Get market statistics and trends for a zip code",
    "compare_listings": "Compare multiple listings side-by-side",
    "search_recent_sales": "Search recently sold properties (comps)",
}


def _print_usage() -> None:
    """Print usage information."""
    print("RentCast MCP CLI -- Direct tool invocation")
    print()
    print("Usage: python cli.py <tool_name> '<json_params>'")
    print()
    print("Available tools:")
    for name, desc in AVAILABLE_TOOLS.items():
        print(f"  {name:30s} {desc}")
    print()
    print("Examples:")
    print("  python cli.py search_sale_listings '{\"zipCode\": \"95123\", \"minBedrooms\": 4}'")
    print("  python cli.py get_property_value '{\"address\": \"5500 Grand Lake Dr, San Antonio, TX, 78244\"}'")
    print("  python cli.py get_market_stats '{\"zipCode\": \"78701\"}'")


async def _run_tool(tool_name: str, params: dict) -> str:
    """Import and run a tool function by name."""
    # Import tool functions from server module
    from rentcast_mcp.server import (
        compare_listings,
        get_listing_details,
        get_market_stats,
        get_property_record,
        get_property_value,
        get_rent_estimate,
        search_recent_sales,
        search_sale_listings,
    )

    tool_map = {
        "search_sale_listings": search_sale_listings,
        "get_listing_details": get_listing_details,
        "get_property_record": get_property_record,
        "get_property_value": get_property_value,
        "get_rent_estimate": get_rent_estimate,
        "get_market_stats": get_market_stats,
        "compare_listings": compare_listings,
        "search_recent_sales": search_recent_sales,
    }

    func = tool_map.get(tool_name)
    if func is None:
        return f"Error: Unknown tool '{tool_name}'. Available tools: {', '.join(tool_map.keys())}"

    result = await func(**params)
    return result


def main() -> None:
    """CLI entry point."""
    if len(sys.argv) < 2:
        _print_usage()
        sys.exit(1)

    tool_name = sys.argv[1]

    if tool_name in ("--help", "-h", "help"):
        _print_usage()
        sys.exit(0)

    if tool_name not in AVAILABLE_TOOLS:
        print(f"Error: Unknown tool '{tool_name}'")
        print(f"Available tools: {', '.join(AVAILABLE_TOOLS.keys())}")
        sys.exit(1)

    # Parse parameters
    params: dict = {}
    if len(sys.argv) >= 3:
        try:
            params = json.loads(sys.argv[2])
        except json.JSONDecodeError as e:
            print(f"Error: Invalid JSON parameters: {e}")
            print(f"Received: {sys.argv[2]}")
            sys.exit(1)

    if not isinstance(params, dict):
        print("Error: Parameters must be a JSON object (dict)")
        sys.exit(1)

    # Run the tool
    result = asyncio.run(_run_tool(tool_name, params))
    print(result)


if __name__ == "__main__":
    main()
