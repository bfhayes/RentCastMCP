"""RentCast MCP Server -- search sale listings, property records, valuations, and market stats."""

from __future__ import annotations

import logging
import os
import sys
from typing import Any

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from rentcast_mcp.client import RentCastAPIError, RentCastClient
from rentcast_mcp.config import Config
from rentcast_mcp.models import (
    Comparable,
    MarketStatEntry,
    MarketStats,
    PropertyRecord,
    RentComparable,
    RentEstimate,
    SaleListing,
    ValueEstimate,
)

load_dotenv()

# All logging to stderr -- stdout is reserved for MCP stdio protocol
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("rentcast-mcp")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_MAX_OUTPUT_CHARS = 60_000  # Truncate output to stay token-friendly

# MCP transport config
_MCP_TRANSPORT = os.getenv("MCP_TRANSPORT", "stdio")
_MCP_HOST = os.getenv("MCP_HOST", "127.0.0.1")
_MCP_PORT = int(os.getenv("MCP_PORT", "8000"))

mcp = FastMCP("rentcast-mcp", host=_MCP_HOST, port=_MCP_PORT)

# ---------------------------------------------------------------------------
# Client Management (lazy singleton)
# ---------------------------------------------------------------------------

_client: RentCastClient | None = None


def _get_client() -> RentCastClient:
    """Return the singleton RentCastClient, creating it on first use."""
    global _client
    if _client is None:
        config = Config()
        _client = RentCastClient(config)
    return _client


# ---------------------------------------------------------------------------
# Formatting Helpers
# ---------------------------------------------------------------------------


def _truncate_output(text: str, limit: int = _MAX_OUTPUT_CHARS) -> str:
    """Truncate text to stay within token limits."""
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n\n... (truncated, {len(text) - limit} chars omitted)"


def _fmt_price(value: float | int | None) -> str:
    """Format a price as $1,234,567."""
    if value is None:
        return "N/A"
    return f"${value:,.0f}"


def _fmt_sqft(value: int | None) -> str:
    """Format square footage."""
    if value is None:
        return "N/A"
    return f"{value:,} sqft"


def _fmt_lot_size(sqft: int | None) -> str:
    """Format lot size in sqft and acres when > 10,000 sqft."""
    if sqft is None:
        return "N/A"
    if sqft > 10_000:
        acres = sqft / 43_560
        return f"{sqft:,} sqft ({acres:.2f} acres)"
    return f"{sqft:,} sqft"


def _fmt_price_per_sqft(price: float | None, sqft: int | None) -> str:
    """Calculate and format price per square foot."""
    if price is None or sqft is None or sqft == 0:
        return "N/A"
    return f"${price / sqft:,.0f}/sqft"


def _fmt_beds_baths(beds: int | None, baths: float | None) -> str:
    """Format bedrooms and bathrooms."""
    bed_str = str(beds) if beds is not None else "?"
    bath_str = str(baths) if baths is not None else "?"
    return f"{bed_str} bed / {bath_str} bath"


def _fmt_hoa(hoa: Any) -> str:
    """Format HOA information."""
    if hoa is None:
        return "None"
    fee = getattr(hoa, "fee", None)
    freq = getattr(hoa, "frequency", None)
    if fee is None or fee == 0:
        return "None"
    freq_str = f" ({freq})" if freq else ""
    return f"${fee:,.0f}{freq_str}"


def _fmt_agent(agent: Any) -> str:
    """Format listing agent information."""
    if agent is None:
        return "N/A"
    parts = []
    if getattr(agent, "name", None):
        parts.append(agent.name)
    if getattr(agent, "company", None):
        parts.append(agent.company)
    if getattr(agent, "phone", None):
        parts.append(agent.phone)
    if getattr(agent, "email", None):
        parts.append(agent.email)
    return " | ".join(parts) if parts else "N/A"


def _fmt_description(desc: str | None, max_len: int = 500) -> str:
    """Truncate description for list views."""
    if not desc:
        return ""
    if len(desc) <= max_len:
        return desc
    return desc[:max_len].rstrip() + "..."


def _fmt_api_status(client: RentCastClient) -> str:
    """Return a status line showing API call usage."""
    return f"[API calls this session: {client.call_count} | Remaining (est.): {client.calls_remaining}]"


# ---------------------------------------------------------------------------
# Listing Formatters
# ---------------------------------------------------------------------------


def _fmt_listing_summary(listing: SaleListing, index: int | None = None) -> str:
    """Format a sale listing as a compact summary line."""
    prefix = f"{index}. " if index is not None else ""
    lines = [
        f"{prefix}{listing.formattedAddress or 'Unknown Address'}",
        f"   Price: {_fmt_price(listing.price)}  |  {_fmt_beds_baths(listing.bedrooms, listing.bathrooms)}  |  {_fmt_sqft(listing.squareFootage)}",
        f"   Lot: {_fmt_lot_size(listing.lotSize)}  |  Year Built: {listing.yearBuilt or 'N/A'}  |  Price/sqft: {_fmt_price_per_sqft(listing.price, listing.squareFootage)}",
        f"   Days on Market: {listing.daysOnMarket if listing.daysOnMarket is not None else 'N/A'}  |  HOA: {_fmt_hoa(listing.hoa)}  |  Status: {listing.status or 'N/A'}",
        f"   Agent: {_fmt_agent(listing.listingAgent)}",
    ]
    if listing.id:
        lines.append(f"   ID: {listing.id}")
    desc = _fmt_description(listing.description)
    if desc:
        lines.append(f"   Description: {desc}")
    return "\n".join(lines)


def _fmt_listing_detail(listing: SaleListing) -> str:
    """Format a sale listing with full detail."""
    lines = [
        "=" * 60,
        f"LISTING: {listing.formattedAddress or 'Unknown Address'}",
        "=" * 60,
        "",
        "PRICE & STATUS",
        f"  Price:           {_fmt_price(listing.price)}",
        f"  Price/sqft:      {_fmt_price_per_sqft(listing.price, listing.squareFootage)}",
        f"  Status:          {listing.status or 'N/A'}",
        f"  Listed Date:     {listing.listedDate or 'N/A'}",
        f"  Days on Market:  {listing.daysOnMarket if listing.daysOnMarket is not None else 'N/A'}",
        f"  Last Seen:       {listing.lastSeenDate or 'N/A'}",
        "",
        "PROPERTY DETAILS",
        f"  Type:            {listing.propertyType or 'N/A'}",
        f"  Bedrooms:        {listing.bedrooms if listing.bedrooms is not None else 'N/A'}",
        f"  Bathrooms:       {listing.bathrooms if listing.bathrooms is not None else 'N/A'}",
        f"  Square Footage:  {_fmt_sqft(listing.squareFootage)}",
        f"  Lot Size:        {_fmt_lot_size(listing.lotSize)}",
        f"  Year Built:      {listing.yearBuilt or 'N/A'}",
        "",
        "LOCATION",
        f"  Address:         {listing.formattedAddress or 'N/A'}",
        f"  City:            {listing.city or 'N/A'}",
        f"  State:           {listing.state or 'N/A'}",
        f"  Zip Code:        {listing.zipCode or 'N/A'}",
        f"  County:          {listing.county or 'N/A'}",
        f"  Coordinates:     {listing.latitude}, {listing.longitude}" if listing.latitude else "  Coordinates:     N/A",
        "",
        "HOA",
        f"  HOA Fee:         {_fmt_hoa(listing.hoa)}",
        "",
        "LISTING AGENT",
        f"  {_fmt_agent(listing.listingAgent)}",
        "",
        f"LISTING ID: {listing.id or 'N/A'}",
    ]
    if listing.description:
        lines.extend(["", "DESCRIPTION", listing.description])
    if listing.photos:
        lines.extend(["", f"PHOTOS: {len(listing.photos)} available"])
        for i, url in enumerate(listing.photos[:5], 1):
            lines.append(f"  {i}. {url}")
        if len(listing.photos) > 5:
            lines.append(f"  ... and {len(listing.photos) - 5} more")
    lines.append("=" * 60)
    return "\n".join(lines)


def _fmt_property_record(prop: PropertyRecord) -> str:
    """Format a property record with owner, tax, and sale history."""
    lines = [
        "=" * 60,
        f"PROPERTY RECORD: {prop.formattedAddress or 'Unknown Address'}",
        "=" * 60,
        "",
        "PROPERTY DETAILS",
        f"  Type:            {prop.propertyType or 'N/A'}",
        f"  Bedrooms:        {prop.bedrooms if prop.bedrooms is not None else 'N/A'}",
        f"  Bathrooms:       {prop.bathrooms if prop.bathrooms is not None else 'N/A'}",
        f"  Square Footage:  {_fmt_sqft(prop.squareFootage)}",
        f"  Lot Size:        {_fmt_lot_size(prop.lotSize)}",
        f"  Year Built:      {prop.yearBuilt or 'N/A'}",
        "",
        "LOCATION",
        f"  Address:         {prop.formattedAddress or 'N/A'}",
        f"  City:            {prop.city or 'N/A'}",
        f"  State:           {prop.state or 'N/A'}",
        f"  Zip Code:        {prop.zipCode or 'N/A'}",
        f"  County:          {prop.county or 'N/A'}",
    ]

    # Owner info
    lines.extend(["", "OWNER INFORMATION"])
    if prop.owner:
        names = prop.owner.names or []
        lines.append(f"  Owner(s):        {', '.join(names) if names else 'N/A'}")
        occ = prop.owner.ownerOccupied
        lines.append(f"  Owner Occupied:  {'Yes' if occ else 'No' if occ is not None else 'N/A'}")
        if prop.owner.mailingAddress:
            ma = prop.owner.mailingAddress
            addr_parts = []
            if ma.get("addressLine1"):
                addr_parts.append(ma["addressLine1"])
            if ma.get("city"):
                addr_parts.append(ma["city"])
            if ma.get("state"):
                addr_parts.append(ma["state"])
            if ma.get("zipCode"):
                addr_parts.append(ma["zipCode"])
            lines.append(f"  Mailing Address: {', '.join(addr_parts) if addr_parts else 'N/A'}")
    else:
        lines.append("  No owner information available")

    # Tax assessments
    lines.extend(["", "TAX ASSESSMENTS"])
    if prop.taxAssessments:
        sorted_years = sorted(prop.taxAssessments.keys(), reverse=True)
        for year_key in sorted_years[:5]:
            ta = prop.taxAssessments[year_key]
            val = _fmt_price(ta.value) if ta.value else "N/A"
            land = _fmt_price(ta.land) if ta.land else "N/A"
            impr = _fmt_price(ta.improvements) if ta.improvements else "N/A"
            lines.append(f"  {ta.year or year_key}: Total {val} (Land: {land}, Improvements: {impr})")
    else:
        lines.append("  No tax assessment data available")

    # Property taxes
    lines.extend(["", "PROPERTY TAXES"])
    if prop.propertyTaxes:
        sorted_years = sorted(prop.propertyTaxes.keys(), reverse=True)
        for year_key in sorted_years[:5]:
            pt = prop.propertyTaxes[year_key]
            amt = _fmt_price(pt.amount) if pt.amount else "N/A"
            lines.append(f"  {pt.year or year_key}: {amt}")
    else:
        lines.append("  No property tax data available")

    # Sale history
    lines.extend(["", "SALE HISTORY"])
    if prop.lastSaleDate or prop.lastSalePrice:
        lines.append(f"  Last Sale: {prop.lastSaleDate or 'N/A'} for {_fmt_price(prop.lastSalePrice)}")
    if prop.saleHistory:
        for sale in prop.saleHistory:
            buyer = f" (Buyer: {sale.buyer})" if sale.buyer else ""
            seller = f" (Seller: {sale.seller})" if sale.seller else ""
            lines.append(f"  {sale.date or 'N/A'}: {_fmt_price(sale.price)}{buyer}{seller}")
    elif not prop.lastSaleDate:
        lines.append("  No sale history available")

    # Features
    if prop.features:
        lines.extend(["", "FEATURES"])
        for key, val in prop.features.items():
            lines.append(f"  {key}: {val}")

    lines.extend(["", f"RECORD ID: {prop.id or 'N/A'}"])
    lines.append("=" * 60)
    return "\n".join(lines)


def _fmt_comparable(comp: Comparable, index: int) -> str:
    """Format a single comparable sale property."""
    lines = [
        f"  {index}. {comp.formattedAddress or 'Unknown'}",
        f"     Sale Price: {_fmt_price(comp.lastSalePrice or comp.price)}  |  {_fmt_beds_baths(comp.bedrooms, comp.bathrooms)}  |  {_fmt_sqft(comp.squareFootage)}",
        f"     Year Built: {comp.yearBuilt or 'N/A'}  |  Lot: {_fmt_lot_size(comp.lotSize)}",
        f"     Sale Date: {comp.lastSaleDate or 'N/A'}  |  Distance: {f'{comp.distance:.1f} mi' if comp.distance is not None else 'N/A'}",
    ]
    if comp.correlation is not None:
        lines.append(f"     Correlation: {comp.correlation:.2f}")
    return "\n".join(lines)


def _fmt_value_estimate(est: ValueEstimate) -> str:
    """Format a value estimate with comparables."""
    lines = [
        "=" * 60,
        f"VALUE ESTIMATE: {est.formattedAddress or 'Property'}",
        "=" * 60,
        "",
        "ESTIMATED VALUE",
        f"  Value:      {_fmt_price(est.price)}",
        f"  Range:      {_fmt_price(est.priceRangeLow)} - {_fmt_price(est.priceRangeHigh)}",
    ]
    if est.price and est.squareFootage and est.squareFootage > 0:
        lines.append(f"  Price/sqft: ${est.price / est.squareFootage:,.0f}/sqft")

    lines.extend([
        "",
        "PROPERTY DETAILS",
        f"  Type:       {est.propertyType or 'N/A'}",
        f"  Beds/Baths: {_fmt_beds_baths(est.bedrooms, est.bathrooms)}",
        f"  Sqft:       {_fmt_sqft(est.squareFootage)}",
        f"  Lot Size:   {_fmt_lot_size(est.lotSize)}",
        f"  Year Built: {est.yearBuilt or 'N/A'}",
    ])

    if est.comparables:
        lines.extend(["", f"COMPARABLE SALES ({len(est.comparables)} properties)"])
        for i, comp in enumerate(est.comparables, 1):
            lines.append(_fmt_comparable(comp, i))
            if i < len(est.comparables):
                lines.append("")
        # Summary stats
        prices = [c.lastSalePrice or c.price for c in est.comparables if (c.lastSalePrice or c.price)]
        if prices:
            avg_price = sum(prices) / len(prices)
            lines.extend([
                "",
                "COMP SUMMARY",
                f"  Average Sale Price: {_fmt_price(avg_price)}",
                f"  Price Range:        {_fmt_price(min(prices))} - {_fmt_price(max(prices))}",
                f"  Number of Comps:    {len(prices)}",
            ])

    lines.append("=" * 60)
    return "\n".join(lines)


def _fmt_rent_comparable(comp: RentComparable, index: int) -> str:
    """Format a single comparable rental property."""
    lines = [
        f"  {index}. {comp.formattedAddress or 'Unknown'}",
        f"     Rent: {_fmt_price(comp.price)}/mo  |  {_fmt_beds_baths(comp.bedrooms, comp.bathrooms)}  |  {_fmt_sqft(comp.squareFootage)}",
        f"     Year Built: {comp.yearBuilt or 'N/A'}  |  Distance: {f'{comp.distance:.1f} mi' if comp.distance is not None else 'N/A'}",
    ]
    if comp.correlation is not None:
        lines.append(f"     Correlation: {comp.correlation:.2f}")
    return "\n".join(lines)


def _fmt_rent_estimate(est: RentEstimate) -> str:
    """Format a rent estimate with comparables."""
    lines = [
        "=" * 60,
        f"RENT ESTIMATE: {est.formattedAddress or 'Property'}",
        "=" * 60,
        "",
        "ESTIMATED RENT",
        f"  Monthly Rent: {_fmt_price(est.rent)}/mo",
        f"  Range:        {_fmt_price(est.rentRangeLow)}/mo - {_fmt_price(est.rentRangeHigh)}/mo",
    ]
    if est.rent and est.squareFootage and est.squareFootage > 0:
        lines.append(f"  Rent/sqft:    ${est.rent / est.squareFootage:.2f}/sqft/mo")

    lines.extend([
        "",
        "PROPERTY DETAILS",
        f"  Type:       {est.propertyType or 'N/A'}",
        f"  Beds/Baths: {_fmt_beds_baths(est.bedrooms, est.bathrooms)}",
        f"  Sqft:       {_fmt_sqft(est.squareFootage)}",
        f"  Lot Size:   {_fmt_lot_size(est.lotSize)}",
        f"  Year Built: {est.yearBuilt or 'N/A'}",
    ])

    if est.comparables:
        lines.extend(["", f"COMPARABLE RENTALS ({len(est.comparables)} properties)"])
        for i, comp in enumerate(est.comparables, 1):
            lines.append(_fmt_rent_comparable(comp, i))
            if i < len(est.comparables):
                lines.append("")
        rents = [c.price for c in est.comparables if c.price]
        if rents:
            avg_rent = sum(rents) / len(rents)
            lines.extend([
                "",
                "COMP SUMMARY",
                f"  Average Rent:  {_fmt_price(avg_rent)}/mo",
                f"  Rent Range:    {_fmt_price(min(rents))}/mo - {_fmt_price(max(rents))}/mo",
                f"  Number of Comps: {len(rents)}",
            ])

    # Investment metrics
    if est.rent:
        lines.extend(["", "INVESTMENT METRICS (estimated)"])
        annual_rent = est.rent * 12
        lines.append(f"  Annual Gross Rent: {_fmt_price(annual_rent)}")

    lines.append("=" * 60)
    return "\n".join(lines)


def _fmt_market_stat_entry(entry: MarketStatEntry) -> str:
    """Format a single market stat data point."""
    parts = [f"  {entry.date or 'N/A'}:"]
    if entry.medianPrice is not None:
        parts.append(f"Median Price: {_fmt_price(entry.medianPrice)}")
    if entry.averagePrice is not None:
        parts.append(f"Avg Price: {_fmt_price(entry.averagePrice)}")
    if entry.totalListings is not None:
        parts.append(f"Listings: {entry.totalListings:,}")
    if entry.averageDaysOnMarket is not None:
        parts.append(f"Avg DOM: {entry.averageDaysOnMarket}")
    if entry.inventory is not None:
        parts.append(f"Inventory: {entry.inventory:,}")
    if entry.averagePricePerSquareFoot is not None:
        parts.append(f"Avg $/sqft: ${entry.averagePricePerSquareFoot:,.0f}")
    return "  |  ".join(parts)


def _fmt_market_stats(stats: MarketStats) -> str:
    """Format market statistics."""
    loc_parts = []
    if stats.city:
        loc_parts.append(stats.city)
    if stats.state:
        loc_parts.append(stats.state)
    if stats.zipCode:
        loc_parts.append(stats.zipCode)
    location = ", ".join(loc_parts) or "Unknown Area"

    lines = [
        "=" * 60,
        f"MARKET STATISTICS: {location}",
        "=" * 60,
    ]
    if stats.county:
        lines.append(f"County: {stats.county}")

    # Sale data
    lines.extend(["", "SALE MARKET TRENDS"])
    if stats.saleData:
        # Show most recent stats prominently
        latest = stats.saleData[-1] if stats.saleData else None
        if latest:
            lines.extend([
                "  CURRENT SNAPSHOT:",
                f"    Median Sale Price:     {_fmt_price(latest.medianPrice)}",
                f"    Average Sale Price:    {_fmt_price(latest.averagePrice)}",
                f"    Avg Price/sqft:        ${latest.averagePricePerSquareFoot:,.0f}" if latest.averagePricePerSquareFoot else "    Avg Price/sqft:        N/A",
                f"    Total Listings:        {latest.totalListings:,}" if latest.totalListings is not None else "    Total Listings:        N/A",
                f"    Inventory:             {latest.inventory:,}" if latest.inventory is not None else "    Inventory:             N/A",
                f"    New Listings:          {latest.newListings:,}" if latest.newListings is not None else "    New Listings:          N/A",
                f"    Avg Days on Market:    {latest.averageDaysOnMarket}" if latest.averageDaysOnMarket is not None else "    Avg Days on Market:    N/A",
                f"    Median Days on Market: {latest.medianDaysOnMarket}" if latest.medianDaysOnMarket is not None else "    Median Days on Market: N/A",
            ])

        # Trend summary: compare first and last
        if len(stats.saleData) >= 2:
            first = stats.saleData[0]
            last = stats.saleData[-1]
            lines.append("")
            lines.append("  PRICE TREND:")
            if first.medianPrice and last.medianPrice:
                change = last.medianPrice - first.medianPrice
                pct = (change / first.medianPrice) * 100
                direction = "up" if change > 0 else "down"
                lines.append(
                    f"    Median price {direction} {_fmt_price(abs(change))} ({pct:+.1f}%) "
                    f"over {len(stats.saleData)} months"
                )

        lines.append("")
        lines.append("  MONTHLY HISTORY:")
        for entry in stats.saleData:
            lines.append(_fmt_market_stat_entry(entry))
    else:
        lines.append("  No sale market data available")

    # Rental data
    lines.extend(["", "RENTAL MARKET TRENDS"])
    if stats.rentalData:
        latest_r = stats.rentalData[-1] if stats.rentalData else None
        if latest_r:
            lines.extend([
                "  CURRENT SNAPSHOT:",
            ])
            if latest_r.medianRent is not None or latest_r.medianPrice is not None:
                rent_val = latest_r.medianRent if latest_r.medianRent is not None else latest_r.medianPrice
                lines.append(f"    Median Rent:           {_fmt_price(rent_val)}/mo")
            if latest_r.averageRent is not None or latest_r.averagePrice is not None:
                rent_val = latest_r.averageRent if latest_r.averageRent is not None else latest_r.averagePrice
                lines.append(f"    Average Rent:          {_fmt_price(rent_val)}/mo")
            if latest_r.totalListings is not None:
                lines.append(f"    Total Rental Listings: {latest_r.totalListings:,}")

        lines.append("")
        lines.append("  MONTHLY HISTORY:")
        for entry in stats.rentalData:
            parts = [f"  {entry.date or 'N/A'}:"]
            if entry.medianRent is not None:
                parts.append(f"Median Rent: {_fmt_price(entry.medianRent)}/mo")
            elif entry.medianPrice is not None:
                parts.append(f"Median Rent: {_fmt_price(entry.medianPrice)}/mo")
            if entry.totalListings is not None:
                parts.append(f"Listings: {entry.totalListings:,}")
            lines.append("  |  ".join(parts))
    else:
        lines.append("  No rental market data available")

    lines.append("=" * 60)
    return "\n".join(lines)


def _fmt_comparison_table(listings: list[SaleListing]) -> str:
    """Format a side-by-side comparison of multiple listings."""
    if not listings:
        return "No listings to compare."

    lines = [
        "=" * 60,
        f"LISTING COMPARISON ({len(listings)} properties)",
        "=" * 60,
        "",
    ]

    # Summary table
    headers = ["#", "Address", "Price", "Bed/Bath", "Sqft", "$/sqft", "Lot", "Year", "DOM", "HOA"]
    rows: list[list[str]] = []
    for i, listing in enumerate(listings, 1):
        rows.append([
            str(i),
            (listing.formattedAddress or "Unknown")[:40],
            _fmt_price(listing.price),
            _fmt_beds_baths(listing.bedrooms, listing.bathrooms),
            _fmt_sqft(listing.squareFootage),
            _fmt_price_per_sqft(listing.price, listing.squareFootage),
            _fmt_lot_size(listing.lotSize),
            str(listing.yearBuilt) if listing.yearBuilt else "N/A",
            str(listing.daysOnMarket) if listing.daysOnMarket is not None else "N/A",
            _fmt_hoa(listing.hoa),
        ])

    for i, row in enumerate(rows):
        lines.append(f"--- Property {row[0]}: {row[1]} ---")
        lines.append(f"  Price:           {row[2]}")
        lines.append(f"  Beds/Baths:      {row[3]}")
        lines.append(f"  Square Footage:  {row[4]}")
        lines.append(f"  Price/sqft:      {row[5]}")
        lines.append(f"  Lot Size:        {row[6]}")
        lines.append(f"  Year Built:      {row[7]}")
        lines.append(f"  Days on Market:  {row[8]}")
        lines.append(f"  HOA:             {row[9]}")
        if listings[i].listingAgent:
            lines.append(f"  Agent:           {_fmt_agent(listings[i].listingAgent)}")
        if listings[i].id:
            lines.append(f"  ID:              {listings[i].id}")
        lines.append("")

    # Aggregated stats
    prices = [l.price for l in listings if l.price]
    sqfts = [l.squareFootage for l in listings if l.squareFootage]
    doms = [l.daysOnMarket for l in listings if l.daysOnMarket is not None]

    if prices:
        lines.append("AGGREGATE COMPARISON")
        lines.append(f"  Price Range:    {_fmt_price(min(prices))} - {_fmt_price(max(prices))}")
        lines.append(f"  Average Price:  {_fmt_price(sum(prices) / len(prices))}")
    if sqfts:
        lines.append(f"  Sqft Range:     {min(sqfts):,} - {max(sqfts):,} sqft")
        lines.append(f"  Average Sqft:   {sum(sqfts) / len(sqfts):,.0f} sqft")
    if prices and sqfts:
        ppsf = [p / s for p, s in zip(prices, sqfts) if s > 0]
        if ppsf:
            lines.append(f"  Avg $/sqft:     ${sum(ppsf) / len(ppsf):,.0f}")
    if doms:
        lines.append(f"  Avg DOM:        {sum(doms) / len(doms):.0f} days")

    lines.append("=" * 60)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Range parameter helpers
# ---------------------------------------------------------------------------


def _build_range_param(
    min_val: int | float | str | None,
    max_val: int | float | str | None,
) -> str | None:
    """Convert min/max values into a RentCast range string like '4-6' or '4'."""
    if min_val is not None and max_val is not None:
        return f"{min_val}-{max_val}"
    elif min_val is not None:
        return str(min_val)
    elif max_val is not None:
        # API doesn't support open-ended max, so use 0 as floor
        return f"0-{max_val}"
    return None


# ---------------------------------------------------------------------------
# MCP Tools -- Sale Listings
# ---------------------------------------------------------------------------


@mcp.tool()
async def search_sale_listings(
    zipCode: str | None = None,
    city: str | None = None,
    state: str | None = None,
    address: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    radius: float | None = None,
    propertyType: str | None = "Single Family",
    minBedrooms: int | None = None,
    maxBedrooms: int | None = None,
    minBathrooms: float | None = None,
    maxBathrooms: float | None = None,
    minPrice: int | None = None,
    maxPrice: int | None = None,
    minSqft: int | None = None,
    maxSqft: int | None = None,
    minLotSize: int | None = None,
    maxLotSize: int | None = None,
    minYearBuilt: int | None = None,
    maxYearBuilt: int | None = None,
    maxDaysOnMarket: int | None = None,
    status: str | None = None,
    limit: int | None = 20,
    offset: int | None = None,
) -> str:
    """Search for homes currently for sale by location, price range, size, and other criteria.

    Args:
        zipCode: 5-digit zip code to search in
        city: City name (case-sensitive)
        state: 2-character state abbreviation (e.g., CA, TX)
        address: Full address string for precise search
        latitude: Latitude for circular radius search
        longitude: Longitude for circular radius search
        radius: Search radius in miles (max 100, requires lat/lng)
        propertyType: Property type filter -- Single Family, Condo, Townhouse, Manufactured, Multi-Family, Apartment, Land
        minBedrooms: Minimum number of bedrooms
        maxBedrooms: Maximum number of bedrooms
        minBathrooms: Minimum number of bathrooms
        maxBathrooms: Maximum number of bathrooms
        minPrice: Minimum listing price
        maxPrice: Maximum listing price
        minSqft: Minimum square footage
        maxSqft: Maximum square footage
        minLotSize: Minimum lot size in square feet
        maxLotSize: Maximum lot size in square feet
        minYearBuilt: Minimum year built
        maxYearBuilt: Maximum year built
        maxDaysOnMarket: Maximum days on market (min 1)
        status: Listing status -- Active (default) or Inactive
        limit: Maximum results to return (1-500, default 20)
        offset: Pagination offset
    """
    try:
        client = _get_client()
        params: dict[str, Any] = {}

        # Location params
        if address:
            params["address"] = address
        if city:
            params["city"] = city
        if state:
            params["state"] = state
        if zipCode:
            params["zipCode"] = zipCode
        if latitude is not None:
            params["latitude"] = latitude
        if longitude is not None:
            params["longitude"] = longitude
        if radius is not None:
            params["radius"] = radius

        # Property type
        if propertyType:
            params["propertyType"] = propertyType

        # Range params
        bedrooms = _build_range_param(minBedrooms, maxBedrooms)
        if bedrooms:
            params["bedrooms"] = bedrooms

        bathrooms = _build_range_param(minBathrooms, maxBathrooms)
        if bathrooms:
            params["bathrooms"] = bathrooms

        price = _build_range_param(minPrice, maxPrice)
        if price:
            params["price"] = price

        sqft = _build_range_param(minSqft, maxSqft)
        if sqft:
            params["squareFootage"] = sqft

        lot = _build_range_param(minLotSize, maxLotSize)
        if lot:
            params["lotSize"] = lot

        year_built = _build_range_param(minYearBuilt, maxYearBuilt)
        if year_built:
            params["yearBuilt"] = year_built

        if maxDaysOnMarket is not None:
            params["daysOld"] = str(maxDaysOnMarket)

        if status:
            params["status"] = status

        if limit:
            params["limit"] = limit
        if offset:
            params["offset"] = offset

        listings, total_count = await client.search_sale_listings(params)

        if not listings:
            result = "No sale listings found matching your criteria."
            result += f"\n\n{_fmt_api_status(client)}"
            return result

        lines = []
        total_str = f" (Total matching: {total_count:,})" if total_count is not None else ""
        lines.append(f"Found {len(listings)} sale listings{total_str}")
        lines.append("")

        for i, listing in enumerate(listings, 1):
            lines.append(_fmt_listing_summary(listing, i))
            lines.append("")

        if total_count and total_count > len(listings):
            current_offset = offset or 0
            next_offset = current_offset + len(listings)
            lines.append(
                f"Showing {current_offset + 1}-{next_offset} of {total_count:,}. "
                f"Use offset={next_offset} to see more."
            )

        lines.append(f"\n{_fmt_api_status(client)}")
        return _truncate_output("\n".join(lines))

    except RentCastAPIError as e:
        return f"Error: {e.message}"
    except Exception as e:
        logger.exception("Unexpected error in search_sale_listings")
        return f"Error: {e}"


@mcp.tool()
async def get_listing_details(listing_id: str) -> str:
    """Get full details for a specific sale listing by its RentCast ID.

    Args:
        listing_id: The RentCast listing ID (returned by search_sale_listings)
    """
    try:
        client = _get_client()
        listing = await client.get_sale_listing(listing_id)
        result = _fmt_listing_detail(listing)
        result += f"\n\n{_fmt_api_status(client)}"
        return _truncate_output(result)

    except RentCastAPIError as e:
        return f"Error: {e.message}"
    except Exception as e:
        logger.exception("Unexpected error in get_listing_details")
        return f"Error: {e}"


# ---------------------------------------------------------------------------
# MCP Tools -- Property Records
# ---------------------------------------------------------------------------


@mcp.tool()
async def get_property_record(address: str) -> str:
    """Get property records including tax history, owner info, and sale history for an address.

    Args:
        address: Full property address (e.g., "5500 Grand Lake Dr, San Antonio, TX, 78244")
    """
    try:
        client = _get_client()
        properties = await client.search_properties({"address": address})

        if not properties:
            return f"No property records found for: {address}\n\n{_fmt_api_status(client)}"

        result = _fmt_property_record(properties[0])

        if len(properties) > 1:
            result += f"\n\n({len(properties) - 1} additional property records found at similar addresses)"

        result += f"\n\n{_fmt_api_status(client)}"
        return _truncate_output(result)

    except RentCastAPIError as e:
        return f"Error: {e.message}"
    except Exception as e:
        logger.exception("Unexpected error in get_property_record")
        return f"Error: {e}"


# ---------------------------------------------------------------------------
# MCP Tools -- Valuations
# ---------------------------------------------------------------------------


@mcp.tool()
async def get_property_value(
    address: str,
    compCount: int | None = 10,
) -> str:
    """Get an automated value estimate (AVM) for a property with comparable sales.

    Args:
        address: Full property address (e.g., "5500 Grand Lake Dr, San Antonio, TX, 78244")
        compCount: Number of comparable properties to include (1-25, default 10)
    """
    try:
        client = _get_client()
        params: dict[str, Any] = {"address": address}
        if compCount is not None:
            params["compCount"] = min(max(compCount, 1), 25)

        estimate = await client.get_value_estimate(params)
        result = _fmt_value_estimate(estimate)
        result += f"\n\n{_fmt_api_status(client)}"
        return _truncate_output(result)

    except RentCastAPIError as e:
        return f"Error: {e.message}"
    except Exception as e:
        logger.exception("Unexpected error in get_property_value")
        return f"Error: {e}"


@mcp.tool()
async def get_rent_estimate(address: str) -> str:
    """Get a rental value estimate for investment analysis of a property.

    Args:
        address: Full property address (e.g., "5500 Grand Lake Dr, San Antonio, TX, 78244")
    """
    try:
        client = _get_client()
        estimate = await client.get_rent_estimate({"address": address})
        result = _fmt_rent_estimate(estimate)

        result += f"\n\n{_fmt_api_status(client)}"
        return _truncate_output(result)

    except RentCastAPIError as e:
        return f"Error: {e.message}"
    except Exception as e:
        logger.exception("Unexpected error in get_rent_estimate")
        return f"Error: {e}"


# ---------------------------------------------------------------------------
# MCP Tools -- Market Statistics
# ---------------------------------------------------------------------------


@mcp.tool()
async def get_market_stats(
    zipCode: str,
    historyRange: int | None = None,
) -> str:
    """Get aggregate market statistics and price trends for a zip code.

    Args:
        zipCode: 5-digit zip code to get market data for
        historyRange: Number of months of history to include (1-24, default 12)
    """
    try:
        client = _get_client()
        params: dict[str, Any] = {"zipCode": zipCode}
        if historyRange is not None:
            params["historyRange"] = min(max(historyRange, 1), 24)

        stats = await client.get_market_stats(params)
        result = _fmt_market_stats(stats)
        result += f"\n\n{_fmt_api_status(client)}"
        return _truncate_output(result)

    except RentCastAPIError as e:
        return f"Error: {e.message}"
    except Exception as e:
        logger.exception("Unexpected error in get_market_stats")
        return f"Error: {e}"


# ---------------------------------------------------------------------------
# MCP Tools -- Comparison
# ---------------------------------------------------------------------------


@mcp.tool()
async def compare_listings(listing_ids: list[str]) -> str:
    """Compare multiple sale listings side-by-side for easy evaluation.

    Args:
        listing_ids: List of RentCast listing IDs to compare (2-10 listings recommended)
    """
    try:
        client = _get_client()

        if not listing_ids:
            return "Error: Please provide at least one listing ID to compare."
        if len(listing_ids) > 20:
            return "Error: Please provide no more than 20 listing IDs to compare (to conserve API calls)."

        listings: list[SaleListing] = []
        errors: list[str] = []

        for lid in listing_ids:
            try:
                listing = await client.get_sale_listing(lid)
                listings.append(listing)
            except RentCastAPIError as e:
                errors.append(f"Could not fetch listing {lid}: {e.message}")
            except Exception as e:
                errors.append(f"Could not fetch listing {lid}: {e}")

        if not listings:
            return "Error: Could not fetch any of the provided listings.\n" + "\n".join(errors)

        result = _fmt_comparison_table(listings)

        if errors:
            result += "\n\nWARNINGS:\n" + "\n".join(f"  - {e}" for e in errors)

        result += f"\n\n{_fmt_api_status(client)}"
        return _truncate_output(result)

    except Exception as e:
        logger.exception("Unexpected error in compare_listings")
        return f"Error: {e}"


# ---------------------------------------------------------------------------
# MCP Tools -- Recent Sales (Comps)
# ---------------------------------------------------------------------------


@mcp.tool()
async def search_recent_sales(
    zipCode: str | None = None,
    address: str | None = None,
    radius: float | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    minBedrooms: int | None = None,
    maxBedrooms: int | None = None,
    minPrice: int | None = None,
    maxPrice: int | None = None,
    saleDateRange: str | None = None,
    propertyType: str | None = "Single Family",
    limit: int | None = 20,
    offset: int | None = None,
) -> str:
    """Search recently sold properties (comparable sales) for pricing evaluation.

    Args:
        zipCode: 5-digit zip code to search in
        address: Full address for location-based search
        radius: Search radius in miles (max 100)
        latitude: Latitude for circular search
        longitude: Longitude for circular search
        minBedrooms: Minimum number of bedrooms
        maxBedrooms: Maximum number of bedrooms
        minPrice: Minimum sale price
        maxPrice: Maximum sale price
        saleDateRange: Date range for sales in YYYY-MM-DD,YYYY-MM-DD format (e.g., "2024-01-01,2025-01-01")
        propertyType: Property type filter -- Single Family, Condo, Townhouse, etc.
        limit: Maximum results to return (1-500, default 20)
        offset: Pagination offset
    """
    try:
        client = _get_client()
        params: dict[str, Any] = {"status": "Inactive"}

        if address:
            params["address"] = address
        if zipCode:
            params["zipCode"] = zipCode
        if latitude is not None:
            params["latitude"] = latitude
        if longitude is not None:
            params["longitude"] = longitude
        if radius is not None:
            params["radius"] = radius

        if propertyType:
            params["propertyType"] = propertyType

        bedrooms = _build_range_param(minBedrooms, maxBedrooms)
        if bedrooms:
            params["bedrooms"] = bedrooms

        price = _build_range_param(minPrice, maxPrice)
        if price:
            params["price"] = price

        if saleDateRange:
            params["saleDateRange"] = saleDateRange

        if limit:
            params["limit"] = limit
        if offset:
            params["offset"] = offset

        listings, total_count = await client.search_sale_listings(params)

        if not listings:
            result = "No recently sold properties found matching your criteria."
            result += f"\n\n{_fmt_api_status(client)}"
            return result

        lines = []
        total_str = f" (Total matching: {total_count:,})" if total_count is not None else ""
        lines.append(f"Found {len(listings)} recently sold properties{total_str}")
        lines.append("")

        for i, listing in enumerate(listings, 1):
            lines.append(_fmt_listing_summary(listing, i))
            lines.append("")

        if total_count and total_count > len(listings):
            current_offset = offset or 0
            next_offset = current_offset + len(listings)
            lines.append(
                f"Showing {current_offset + 1}-{next_offset} of {total_count:,}. "
                f"Use offset={next_offset} to see more."
            )

        lines.append(f"\n{_fmt_api_status(client)}")
        return _truncate_output("\n".join(lines))

    except RentCastAPIError as e:
        return f"Error: {e.message}"
    except Exception as e:
        logger.exception("Unexpected error in search_recent_sales")
        return f"Error: {e}"


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main():
    mcp.run(transport=_MCP_TRANSPORT)


if __name__ == "__main__":
    main()
