"""Tests for RentCast MCP server with mocked API calls."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from rentcast_mcp.client import RentCastAPIError, RentCastClient
from rentcast_mcp.config import Config
from rentcast_mcp.models import (
    Comparable,
    HOA,
    ListingAgent,
    MarketStatEntry,
    MarketStats,
    Owner,
    PropertyRecord,
    PropertyTax,
    RentComparable,
    RentEstimate,
    SaleHistory,
    SaleListing,
    TaxAssessment,
    ValueEstimate,
)
from rentcast_mcp.server import (
    _build_range_param,
    _fmt_agent,
    _fmt_beds_baths,
    _fmt_comparison_table,
    _fmt_description,
    _fmt_hoa,
    _fmt_listing_detail,
    _fmt_listing_summary,
    _fmt_lot_size,
    _fmt_market_stats,
    _fmt_price,
    _fmt_price_per_sqft,
    _fmt_property_record,
    _fmt_rent_estimate,
    _fmt_sqft,
    _fmt_value_estimate,
    _truncate_output,
    mcp,
)


# ---------------------------------------------------------------------------
# Formatting Helper Tests
# ---------------------------------------------------------------------------


class TestTruncateOutput:
    def test_short_text_unchanged(self):
        text = "Hello, world!"
        assert _truncate_output(text) == text

    def test_long_text_truncated(self):
        text = "x" * 70_000
        result = _truncate_output(text)
        assert len(result) < 70_000
        assert "truncated" in result
        assert "10000 chars omitted" in result

    def test_custom_limit(self):
        text = "abcdefghij"
        result = _truncate_output(text, limit=5)
        assert result.startswith("abcde")
        assert "truncated" in result


class TestFmtPrice:
    def test_none(self):
        assert _fmt_price(None) == "N/A"

    def test_integer(self):
        assert _fmt_price(1900000) == "$1,900,000"

    def test_float(self):
        assert _fmt_price(1234567.89) == "$1,234,568"

    def test_zero(self):
        assert _fmt_price(0) == "$0"


class TestFmtSqft:
    def test_none(self):
        assert _fmt_sqft(None) == "N/A"

    def test_value(self):
        assert _fmt_sqft(2384) == "2,384 sqft"


class TestFmtLotSize:
    def test_none(self):
        assert _fmt_lot_size(None) == "N/A"

    def test_small_lot(self):
        assert _fmt_lot_size(5000) == "5,000 sqft"

    def test_large_lot_shows_acres(self):
        result = _fmt_lot_size(43560)
        assert "43,560 sqft" in result
        assert "1.00 acres" in result

    def test_large_lot_partial_acres(self):
        result = _fmt_lot_size(21780)
        assert "21,780 sqft" in result
        assert "0.50 acres" in result


class TestFmtPricePerSqft:
    def test_none_price(self):
        assert _fmt_price_per_sqft(None, 2000) == "N/A"

    def test_none_sqft(self):
        assert _fmt_price_per_sqft(500000, None) == "N/A"

    def test_zero_sqft(self):
        assert _fmt_price_per_sqft(500000, 0) == "N/A"

    def test_valid(self):
        assert _fmt_price_per_sqft(500000, 2000) == "$250/sqft"


class TestFmtBedsBaths:
    def test_both(self):
        assert _fmt_beds_baths(3, 2.5) == "3 bed / 2.5 bath"

    def test_none_beds(self):
        assert _fmt_beds_baths(None, 2) == "? bed / 2 bath"

    def test_none_baths(self):
        assert _fmt_beds_baths(3, None) == "3 bed / ? bath"


class TestFmtHoa:
    def test_none(self):
        assert _fmt_hoa(None) == "None"

    def test_zero_fee(self):
        hoa = HOA(fee=0, frequency="Monthly")
        assert _fmt_hoa(hoa) == "None"

    def test_with_fee(self):
        hoa = HOA(fee=250, frequency="Monthly")
        assert _fmt_hoa(hoa) == "$250 (Monthly)"

    def test_fee_no_frequency(self):
        hoa = HOA(fee=350)
        assert _fmt_hoa(hoa) == "$350"


class TestFmtAgent:
    def test_none(self):
        assert _fmt_agent(None) == "N/A"

    def test_full_agent(self):
        agent = ListingAgent(name="John Smith", company="RE/MAX", phone="555-1234", email="john@remax.com")
        result = _fmt_agent(agent)
        assert "John Smith" in result
        assert "RE/MAX" in result
        assert "555-1234" in result

    def test_empty_agent(self):
        agent = ListingAgent()
        assert _fmt_agent(agent) == "N/A"


class TestFmtDescription:
    def test_none(self):
        assert _fmt_description(None) == ""

    def test_short(self):
        assert _fmt_description("Nice house") == "Nice house"

    def test_long(self):
        desc = "x" * 600
        result = _fmt_description(desc, max_len=500)
        assert len(result) <= 510  # 500 + "..."
        assert result.endswith("...")


class TestBuildRangeParam:
    def test_both_values(self):
        assert _build_range_param(4, 6) == "4-6"

    def test_min_only(self):
        assert _build_range_param(4, None) == "4"

    def test_max_only(self):
        assert _build_range_param(None, 6) == "0-6"

    def test_neither(self):
        assert _build_range_param(None, None) is None

    def test_string_values(self):
        assert _build_range_param("1500", "3000") == "1500-3000"


# ---------------------------------------------------------------------------
# Model Tests
# ---------------------------------------------------------------------------


class TestModels:
    def test_sale_listing_from_dict(self):
        data = {
            "id": "abc123",
            "formattedAddress": "123 Main St, Austin, TX 78701",
            "price": 450000,
            "bedrooms": 3,
            "bathrooms": 2.0,
            "squareFootage": 1800,
            "yearBuilt": 2005,
            "status": "Active",
        }
        listing = SaleListing.model_validate(data)
        assert listing.id == "abc123"
        assert listing.price == 450000
        assert listing.bedrooms == 3

    def test_sale_listing_extra_fields(self):
        data = {
            "id": "abc123",
            "formattedAddress": "123 Main St",
            "unknownField": "should not crash",
        }
        listing = SaleListing.model_validate(data)
        assert listing.id == "abc123"

    def test_property_record(self):
        data = {
            "id": "prop1",
            "formattedAddress": "456 Oak Ave",
            "owner": {"names": ["Jane Doe"], "ownerOccupied": True},
            "taxAssessments": {
                "2023": {"year": 2023, "value": 400000, "land": 100000, "improvements": 300000}
            },
        }
        prop = PropertyRecord.model_validate(data)
        assert prop.owner.names == ["Jane Doe"]
        assert prop.taxAssessments["2023"].value == 400000

    def test_value_estimate(self):
        data = {
            "price": 500000,
            "priceRangeLow": 450000,
            "priceRangeHigh": 550000,
            "comparables": [
                {"formattedAddress": "789 Elm St", "lastSalePrice": 480000, "squareFootage": 2000}
            ],
        }
        est = ValueEstimate.model_validate(data)
        assert est.price == 500000
        assert len(est.comparables) == 1

    def test_rent_estimate(self):
        data = {
            "rent": 2500,
            "rentRangeLow": 2200,
            "rentRangeHigh": 2800,
        }
        est = RentEstimate.model_validate(data)
        assert est.rent == 2500

    def test_market_stats(self):
        data = {
            "zipCode": "78701",
            "city": "Austin",
            "state": "TX",
            "saleData": [
                {"date": "2024-01", "medianPrice": 500000, "totalListings": 120}
            ],
        }
        stats = MarketStats.model_validate(data)
        assert stats.zipCode == "78701"
        assert len(stats.saleData) == 1


# ---------------------------------------------------------------------------
# Formatter Integration Tests (with model objects)
# ---------------------------------------------------------------------------


class TestListingFormatters:
    def _make_listing(self, **overrides) -> SaleListing:
        defaults = {
            "id": "test-id-123",
            "formattedAddress": "100 Test Dr, Austin, TX 78701",
            "city": "Austin",
            "state": "TX",
            "zipCode": "78701",
            "propertyType": "Single Family",
            "bedrooms": 4,
            "bathrooms": 3.0,
            "squareFootage": 2500,
            "lotSize": 8000,
            "yearBuilt": 2010,
            "price": 650000,
            "status": "Active",
            "listedDate": "2024-06-15",
            "daysOnMarket": 30,
            "hoa": {"fee": 150, "frequency": "Monthly"},
            "listingAgent": {"name": "Agent Smith", "company": "Matrix Realty", "phone": "555-0001"},
            "description": "Beautiful single-family home in a quiet neighborhood.",
        }
        defaults.update(overrides)
        return SaleListing.model_validate(defaults)

    def test_listing_summary(self):
        listing = self._make_listing()
        result = _fmt_listing_summary(listing, 1)
        assert "100 Test Dr" in result
        assert "$650,000" in result
        assert "4 bed" in result
        assert "3.0 bath" in result
        assert "2,500 sqft" in result
        assert "$260/sqft" in result
        assert "2010" in result
        assert "30" in result  # days on market
        assert "$150" in result  # HOA
        assert "Agent Smith" in result
        assert "test-id-123" in result

    def test_listing_detail(self):
        listing = self._make_listing(
            photos=["http://example.com/photo1.jpg", "http://example.com/photo2.jpg"]
        )
        result = _fmt_listing_detail(listing)
        assert "LISTING:" in result
        assert "100 Test Dr" in result
        assert "$650,000" in result
        assert "PROPERTY DETAILS" in result
        assert "LOCATION" in result
        assert "HOA" in result
        assert "PHOTOS: 2 available" in result

    def test_listing_detail_no_photos(self):
        listing = self._make_listing(photos=None)
        result = _fmt_listing_detail(listing)
        assert "PHOTOS" not in result

    def test_comparison_table(self):
        listings = [
            self._make_listing(id="a1", price=500000, squareFootage=2000),
            self._make_listing(id="a2", price=600000, squareFootage=2400),
            self._make_listing(id="a3", price=700000, squareFootage=2800),
        ]
        result = _fmt_comparison_table(listings)
        assert "LISTING COMPARISON" in result
        assert "3 properties" in result
        assert "AGGREGATE COMPARISON" in result
        assert "$500,000" in result
        assert "$700,000" in result

    def test_comparison_empty(self):
        result = _fmt_comparison_table([])
        assert "No listings" in result


class TestPropertyRecordFormatter:
    def test_full_record(self):
        prop = PropertyRecord.model_validate({
            "id": "prop-1",
            "formattedAddress": "200 Record Ln, Dallas, TX 75201",
            "propertyType": "Single Family",
            "bedrooms": 3,
            "bathrooms": 2.0,
            "squareFootage": 1800,
            "lotSize": 6500,
            "yearBuilt": 1995,
            "owner": {
                "names": ["Bob Builder"],
                "ownerOccupied": True,
                "mailingAddress": {"addressLine1": "200 Record Ln", "city": "Dallas", "state": "TX", "zipCode": "75201"},
            },
            "taxAssessments": {
                "2023": {"year": 2023, "value": 350000, "land": 80000, "improvements": 270000},
            },
            "propertyTaxes": {
                "2023": {"year": 2023, "amount": 7500},
            },
            "lastSaleDate": "2020-03-15",
            "lastSalePrice": 310000,
        })
        result = _fmt_property_record(prop)
        assert "PROPERTY RECORD" in result
        assert "Bob Builder" in result
        assert "Owner Occupied:  Yes" in result
        assert "$350,000" in result
        assert "$7,500" in result
        assert "2020-03-15" in result
        assert "$310,000" in result


class TestValueEstimateFormatter:
    def test_with_comps(self):
        est = ValueEstimate.model_validate({
            "price": 500000,
            "priceRangeLow": 450000,
            "priceRangeHigh": 550000,
            "formattedAddress": "300 Value Way, Austin, TX",
            "propertyType": "Single Family",
            "bedrooms": 3,
            "bathrooms": 2.0,
            "squareFootage": 2000,
            "comparables": [
                {
                    "formattedAddress": "301 Value Way",
                    "lastSalePrice": 480000,
                    "squareFootage": 1900,
                    "bedrooms": 3,
                    "bathrooms": 2.0,
                    "yearBuilt": 2008,
                    "distance": 0.3,
                    "correlation": 0.95,
                },
                {
                    "formattedAddress": "305 Value Way",
                    "lastSalePrice": 520000,
                    "squareFootage": 2100,
                    "bedrooms": 4,
                    "bathrooms": 2.5,
                    "yearBuilt": 2010,
                    "distance": 0.5,
                },
            ],
        })
        result = _fmt_value_estimate(est)
        assert "VALUE ESTIMATE" in result
        assert "$500,000" in result
        assert "$450,000" in result
        assert "$550,000" in result
        assert "COMPARABLE SALES (2 properties)" in result
        assert "301 Value Way" in result
        assert "0.95" in result  # correlation
        assert "COMP SUMMARY" in result


class TestRentEstimateFormatter:
    def test_with_comps(self):
        est = RentEstimate.model_validate({
            "rent": 2500,
            "rentRangeLow": 2200,
            "rentRangeHigh": 2800,
            "formattedAddress": "400 Rent Ct, Austin, TX",
            "squareFootage": 2000,
            "comparables": [
                {
                    "formattedAddress": "401 Rent Ct",
                    "price": 2400,
                    "squareFootage": 1900,
                    "distance": 0.2,
                },
            ],
        })
        result = _fmt_rent_estimate(est)
        assert "RENT ESTIMATE" in result
        assert "$2,500" in result
        assert "$2,200" in result
        assert "$2,800" in result
        assert "INVESTMENT METRICS" in result
        assert "$30,000" in result  # annual gross rent


class TestMarketStatsFormatter:
    def test_with_data(self):
        stats = MarketStats.model_validate({
            "zipCode": "78701",
            "city": "Austin",
            "state": "TX",
            "county": "Travis",
            "saleData": [
                {
                    "date": "2024-01",
                    "medianPrice": 450000,
                    "averagePrice": 480000,
                    "totalListings": 100,
                    "averageDaysOnMarket": 35,
                    "averagePricePerSquareFoot": 250,
                },
                {
                    "date": "2024-06",
                    "medianPrice": 470000,
                    "averagePrice": 500000,
                    "totalListings": 120,
                    "averageDaysOnMarket": 30,
                    "averagePricePerSquareFoot": 260,
                },
            ],
            "rentalData": [
                {
                    "date": "2024-06",
                    "medianRent": 2500,
                    "totalListings": 80,
                },
            ],
        })
        result = _fmt_market_stats(stats)
        assert "MARKET STATISTICS" in result
        assert "Austin" in result
        assert "78701" in result
        assert "SALE MARKET TRENDS" in result
        assert "PRICE TREND" in result
        assert "RENTAL MARKET TRENDS" in result
        assert "$2,500" in result


# ---------------------------------------------------------------------------
# Tool Registration Tests
# ---------------------------------------------------------------------------


class TestToolRegistration:
    def test_tool_count(self):
        tools = mcp._tool_manager._tools
        assert len(tools) == 8

    def test_all_expected_tools_present(self):
        tools = mcp._tool_manager._tools
        expected = [
            "search_sale_listings",
            "get_listing_details",
            "get_property_record",
            "get_property_value",
            "get_rent_estimate",
            "get_market_stats",
            "compare_listings",
            "search_recent_sales",
        ]
        for name in expected:
            assert name in tools, f"Missing tool: {name}"

    def test_no_unexpected_tools(self):
        tool_names = set(mcp._tool_manager._tools.keys())
        expected = {
            "search_sale_listings",
            "get_listing_details",
            "get_property_record",
            "get_property_value",
            "get_rent_estimate",
            "get_market_stats",
            "compare_listings",
            "search_recent_sales",
        }
        assert tool_names == expected


# ---------------------------------------------------------------------------
# Tool Tests with Mocked API
# ---------------------------------------------------------------------------


def _make_mock_client() -> RentCastClient:
    """Create a mock RentCastClient with a fake config."""
    config = MagicMock(spec=Config)
    config.API_KEY = "test-key"
    config.BASE_URL = "https://api.rentcast.io/v1"
    config.TIMEOUT = 30
    config.FREE_TIER_LIMIT = 50
    client = RentCastClient(config)
    return client


@pytest.fixture
def mock_client(monkeypatch):
    """Replace _get_client() to return a mock RentCastClient."""
    client = _make_mock_client()
    monkeypatch.setattr("rentcast_mcp.server._get_client", lambda: client)
    return client


class TestSearchSaleListings:
    async def test_basic_search(self, mock_client):
        listing_data = {
            "id": "sale-1",
            "formattedAddress": "100 Main St, Austin, TX 78701",
            "price": 500000,
            "bedrooms": 3,
            "bathrooms": 2.0,
            "squareFootage": 2000,
            "status": "Active",
            "daysOnMarket": 15,
        }
        mock_client.search_sale_listings = AsyncMock(
            return_value=([SaleListing.model_validate(listing_data)], 1)
        )

        from rentcast_mcp.server import search_sale_listings

        result = await search_sale_listings(zipCode="78701")
        assert "100 Main St" in result
        assert "$500,000" in result
        assert "3 bed" in result
        assert "Found 1 sale listings" in result

    async def test_no_results(self, mock_client):
        mock_client.search_sale_listings = AsyncMock(return_value=([], None))

        from rentcast_mcp.server import search_sale_listings

        result = await search_sale_listings(zipCode="00000")
        assert "No sale listings found" in result

    async def test_api_error(self, mock_client):
        mock_client.search_sale_listings = AsyncMock(
            side_effect=RentCastAPIError(401, "Unauthorized. Check your RENTCAST_API_KEY.")
        )

        from rentcast_mcp.server import search_sale_listings

        result = await search_sale_listings(zipCode="78701")
        assert "Error:" in result
        assert "Unauthorized" in result

    async def test_range_params(self, mock_client):
        mock_client.search_sale_listings = AsyncMock(return_value=([], None))

        from rentcast_mcp.server import search_sale_listings

        await search_sale_listings(
            zipCode="78701", minBedrooms=3, maxBedrooms=5, minPrice=400000, maxPrice=700000
        )

        call_args = mock_client.search_sale_listings.call_args[0][0]
        assert call_args["bedrooms"] == "3-5"
        assert call_args["price"] == "400000-700000"

    async def test_pagination_info(self, mock_client):
        listings = [
            SaleListing.model_validate({
                "id": f"s-{i}",
                "formattedAddress": f"{i} Test St",
                "price": 400000 + i * 10000,
            })
            for i in range(5)
        ]
        mock_client.search_sale_listings = AsyncMock(return_value=(listings, 50))

        from rentcast_mcp.server import search_sale_listings

        result = await search_sale_listings(zipCode="78701", limit=5)
        assert "Showing 1-5 of 50" in result
        assert "offset=5" in result


class TestGetListingDetails:
    async def test_success(self, mock_client):
        listing_data = {
            "id": "detail-1",
            "formattedAddress": "200 Detail Ave, Austin, TX 78701",
            "price": 750000,
            "bedrooms": 4,
            "bathrooms": 3.0,
            "squareFootage": 2800,
            "yearBuilt": 2015,
            "status": "Active",
            "description": "Stunning modern home with pool.",
        }
        mock_client.get_sale_listing = AsyncMock(
            return_value=SaleListing.model_validate(listing_data)
        )

        from rentcast_mcp.server import get_listing_details

        result = await get_listing_details(listing_id="detail-1")
        assert "200 Detail Ave" in result
        assert "$750,000" in result
        assert "Stunning modern home" in result
        assert "LISTING:" in result

    async def test_not_found(self, mock_client):
        mock_client.get_sale_listing = AsyncMock(
            side_effect=RentCastAPIError(404, "Resource not found. Check the ID or address provided.")
        )

        from rentcast_mcp.server import get_listing_details

        result = await get_listing_details(listing_id="nonexistent")
        assert "Error:" in result
        assert "not found" in result


class TestGetPropertyRecord:
    async def test_success(self, mock_client):
        prop_data = {
            "id": "prop-1",
            "formattedAddress": "300 Record Blvd, Dallas, TX 75201",
            "bedrooms": 3,
            "bathrooms": 2.0,
            "squareFootage": 1800,
            "owner": {"names": ["Alice Wonderland"], "ownerOccupied": True},
        }
        mock_client.search_properties = AsyncMock(
            return_value=[PropertyRecord.model_validate(prop_data)]
        )

        from rentcast_mcp.server import get_property_record

        result = await get_property_record(address="300 Record Blvd, Dallas, TX 75201")
        assert "300 Record Blvd" in result
        assert "Alice Wonderland" in result
        assert "PROPERTY RECORD" in result

    async def test_no_records(self, mock_client):
        mock_client.search_properties = AsyncMock(return_value=[])

        from rentcast_mcp.server import get_property_record

        result = await get_property_record(address="Nowhere St")
        assert "No property records found" in result


class TestGetPropertyValue:
    async def test_success(self, mock_client):
        est_data = {
            "price": 600000,
            "priceRangeLow": 550000,
            "priceRangeHigh": 650000,
            "formattedAddress": "400 Value St, Austin, TX",
            "squareFootage": 2200,
            "comparables": [
                {"formattedAddress": "401 Value St", "lastSalePrice": 580000, "squareFootage": 2100},
            ],
        }
        mock_client.get_value_estimate = AsyncMock(
            return_value=ValueEstimate.model_validate(est_data)
        )

        from rentcast_mcp.server import get_property_value

        result = await get_property_value(address="400 Value St, Austin, TX")
        assert "VALUE ESTIMATE" in result
        assert "$600,000" in result
        assert "$550,000" in result
        assert "COMPARABLE SALES" in result


class TestGetRentEstimate:
    async def test_success(self, mock_client):
        est_data = {
            "rent": 2800,
            "rentRangeLow": 2500,
            "rentRangeHigh": 3100,
            "formattedAddress": "500 Rent Way, Austin, TX",
        }
        mock_client.get_rent_estimate = AsyncMock(
            return_value=RentEstimate.model_validate(est_data)
        )

        from rentcast_mcp.server import get_rent_estimate

        result = await get_rent_estimate(address="500 Rent Way, Austin, TX")
        assert "RENT ESTIMATE" in result
        assert "$2,800" in result
        assert "INVESTMENT METRICS" in result


class TestGetMarketStats:
    async def test_success(self, mock_client):
        stats_data = {
            "zipCode": "78701",
            "city": "Austin",
            "state": "TX",
            "saleData": [
                {"date": "2024-01", "medianPrice": 500000, "totalListings": 100},
            ],
        }
        mock_client.get_market_stats = AsyncMock(
            return_value=MarketStats.model_validate(stats_data)
        )

        from rentcast_mcp.server import get_market_stats

        result = await get_market_stats(zipCode="78701")
        assert "MARKET STATISTICS" in result
        assert "Austin" in result
        assert "$500,000" in result


class TestCompareListings:
    async def test_compare_two(self, mock_client):
        listings = [
            SaleListing.model_validate({
                "id": "c1",
                "formattedAddress": "1 Compare St",
                "price": 500000,
                "squareFootage": 2000,
                "bedrooms": 3,
                "bathrooms": 2.0,
            }),
            SaleListing.model_validate({
                "id": "c2",
                "formattedAddress": "2 Compare St",
                "price": 600000,
                "squareFootage": 2400,
                "bedrooms": 4,
                "bathrooms": 2.5,
            }),
        ]
        mock_client.get_sale_listing = AsyncMock(side_effect=listings)

        from rentcast_mcp.server import compare_listings

        result = await compare_listings(listing_ids=["c1", "c2"])
        assert "LISTING COMPARISON" in result
        assert "2 properties" in result
        assert "1 Compare St" in result
        assert "2 Compare St" in result
        assert "AGGREGATE COMPARISON" in result

    async def test_empty_ids(self, mock_client):
        from rentcast_mcp.server import compare_listings

        result = await compare_listings(listing_ids=[])
        assert "Error:" in result

    async def test_partial_failure(self, mock_client):
        listing = SaleListing.model_validate({
            "id": "c1",
            "formattedAddress": "1 Compare St",
            "price": 500000,
        })
        mock_client.get_sale_listing = AsyncMock(
            side_effect=[listing, RentCastAPIError(404, "Not found")]
        )

        from rentcast_mcp.server import compare_listings

        result = await compare_listings(listing_ids=["c1", "c2"])
        assert "1 Compare St" in result
        assert "WARNING" in result
        assert "Not found" in result


class TestSearchRecentSales:
    async def test_basic_search(self, mock_client):
        listing_data = {
            "id": "sold-1",
            "formattedAddress": "600 Sold Ln, Austin, TX 78701",
            "price": 480000,
            "status": "Inactive",
            "bedrooms": 3,
            "bathrooms": 2.0,
        }
        mock_client.search_sale_listings = AsyncMock(
            return_value=([SaleListing.model_validate(listing_data)], 1)
        )

        from rentcast_mcp.server import search_recent_sales

        result = await search_recent_sales(zipCode="78701")
        assert "600 Sold Ln" in result
        assert "$480,000" in result

        # Verify status=Inactive was passed
        call_args = mock_client.search_sale_listings.call_args[0][0]
        assert call_args["status"] == "Inactive"


# ---------------------------------------------------------------------------
# Client Tests
# ---------------------------------------------------------------------------


class TestRentCastClient:
    def test_call_counter(self):
        client = _make_mock_client()
        assert client.call_count == 0
        assert client.calls_remaining == 50

    def test_rate_limit_warning_low(self):
        client = _make_mock_client()
        client._call_count = 45
        warning = client._rate_limit_warning()
        assert "WARNING" in warning
        assert "5 API calls remaining" in warning

    def test_rate_limit_warning_ok(self):
        client = _make_mock_client()
        client._call_count = 10
        warning = client._rate_limit_warning()
        assert warning == ""
