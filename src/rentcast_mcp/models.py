"""Pydantic models for RentCast API responses."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Shared / Nested Models
# ---------------------------------------------------------------------------

class HOA(BaseModel):
    """Homeowners association fee details."""

    model_config = {"populate_by_name": True, "extra": "allow"}

    fee: float | None = None
    frequency: str | None = None


class ListingAgent(BaseModel):
    """Listing agent contact information."""

    model_config = {"populate_by_name": True, "extra": "allow"}

    name: str | None = None
    phone: str | None = None
    email: str | None = None
    company: str | None = None


# ---------------------------------------------------------------------------
# Sale Listing
# ---------------------------------------------------------------------------

class SaleListing(BaseModel):
    """A for-sale property listing from the RentCast API."""

    model_config = {"populate_by_name": True, "extra": "allow"}

    id: str | None = None
    formattedAddress: str | None = None
    addressLine1: str | None = None
    addressLine2: str | None = None
    city: str | None = None
    state: str | None = None
    zipCode: str | None = None
    county: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    propertyType: str | None = None
    bedrooms: int | None = None
    bathrooms: float | None = None
    squareFootage: int | None = None
    lotSize: int | None = None
    yearBuilt: int | None = None
    hoa: HOA | None = None
    price: float | None = None
    status: str | None = None
    listedDate: str | None = None
    lastSeenDate: str | None = None
    daysOnMarket: int | None = None
    description: str | None = None
    listingAgent: ListingAgent | None = None
    photos: list[str] | None = None
    removedDate: str | None = None
    createdDate: str | None = None


# ---------------------------------------------------------------------------
# Property Record
# ---------------------------------------------------------------------------

class Owner(BaseModel):
    """Property owner information."""

    model_config = {"populate_by_name": True, "extra": "allow"}

    names: list[str] | None = None
    mailingAddress: dict[str, Any] | None = None
    ownerOccupied: bool | None = None


class TaxAssessment(BaseModel):
    """Tax assessment record for a given year."""

    model_config = {"populate_by_name": True, "extra": "allow"}

    year: int | None = None
    value: float | None = None
    land: float | None = None
    improvements: float | None = None


class PropertyTax(BaseModel):
    """Property tax record for a given year."""

    model_config = {"populate_by_name": True, "extra": "allow"}

    year: int | None = None
    amount: float | None = None


class SaleHistory(BaseModel):
    """Historical sale transaction."""

    model_config = {"populate_by_name": True, "extra": "allow"}

    date: str | None = None
    price: float | None = None
    buyer: str | None = None
    seller: str | None = None


class PropertyRecord(BaseModel):
    """A property record with owner, tax, and sale history data."""

    model_config = {"populate_by_name": True, "extra": "allow"}

    id: str | None = None
    formattedAddress: str | None = None
    addressLine1: str | None = None
    addressLine2: str | None = None
    city: str | None = None
    state: str | None = None
    zipCode: str | None = None
    county: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    propertyType: str | None = None
    bedrooms: int | None = None
    bathrooms: float | None = None
    squareFootage: int | None = None
    lotSize: int | None = None
    yearBuilt: int | None = None
    owner: Owner | None = None
    taxAssessments: dict[str, TaxAssessment] | None = None
    propertyTaxes: dict[str, PropertyTax] | None = None
    saleHistory: list[SaleHistory] | None = None
    features: dict[str, Any] | None = None
    lastSaleDate: str | None = None
    lastSalePrice: float | None = None


# ---------------------------------------------------------------------------
# Value Estimate (AVM)
# ---------------------------------------------------------------------------

class Comparable(BaseModel):
    """A comparable property used in AVM calculations."""

    model_config = {"populate_by_name": True, "extra": "allow"}

    id: str | None = None
    formattedAddress: str | None = None
    city: str | None = None
    state: str | None = None
    zipCode: str | None = None
    propertyType: str | None = None
    bedrooms: int | None = None
    bathrooms: float | None = None
    squareFootage: int | None = None
    lotSize: int | None = None
    yearBuilt: int | None = None
    price: float | None = None
    lastSaleDate: str | None = None
    lastSalePrice: float | None = None
    distance: float | None = None
    correlation: float | None = None
    listedDate: str | None = None
    daysOnMarket: int | None = None


class ValueEstimate(BaseModel):
    """Automated Valuation Model (AVM) result."""

    model_config = {"populate_by_name": True, "extra": "allow"}

    price: float | None = None
    priceRangeLow: float | None = None
    priceRangeHigh: float | None = None
    comparables: list[Comparable] | None = None
    # Property details echoed back
    formattedAddress: str | None = None
    city: str | None = None
    state: str | None = None
    zipCode: str | None = None
    propertyType: str | None = None
    bedrooms: int | None = None
    bathrooms: float | None = None
    squareFootage: int | None = None
    lotSize: int | None = None
    yearBuilt: int | None = None
    latitude: float | None = None
    longitude: float | None = None


# ---------------------------------------------------------------------------
# Rent Estimate
# ---------------------------------------------------------------------------

class RentComparable(BaseModel):
    """A comparable rental property."""

    model_config = {"populate_by_name": True, "extra": "allow"}

    id: str | None = None
    formattedAddress: str | None = None
    city: str | None = None
    state: str | None = None
    zipCode: str | None = None
    propertyType: str | None = None
    bedrooms: int | None = None
    bathrooms: float | None = None
    squareFootage: int | None = None
    lotSize: int | None = None
    yearBuilt: int | None = None
    price: float | None = None
    lastSeenDate: str | None = None
    distance: float | None = None
    correlation: float | None = None
    daysOnMarket: int | None = None


class RentEstimate(BaseModel):
    """Rent estimate (AVM) result."""

    model_config = {"populate_by_name": True, "extra": "allow"}

    rent: float | None = None
    rentRangeLow: float | None = None
    rentRangeHigh: float | None = None
    comparables: list[RentComparable] | None = None
    # Property details echoed back
    formattedAddress: str | None = None
    city: str | None = None
    state: str | None = None
    zipCode: str | None = None
    propertyType: str | None = None
    bedrooms: int | None = None
    bathrooms: float | None = None
    squareFootage: int | None = None
    lotSize: int | None = None
    yearBuilt: int | None = None
    latitude: float | None = None
    longitude: float | None = None


# ---------------------------------------------------------------------------
# Market Statistics
# ---------------------------------------------------------------------------

class MarketStatEntry(BaseModel):
    """A single month's market statistic data point."""

    model_config = {"populate_by_name": True, "extra": "allow"}

    date: str | None = None
    averagePrice: float | None = None
    medianPrice: float | None = None
    averageRent: float | None = None
    medianRent: float | None = None
    totalListings: int | None = None
    averageDaysOnMarket: int | None = None
    medianDaysOnMarket: int | None = None
    averageSquareFootage: int | None = None
    medianSquareFootage: int | None = None
    averagePricePerSquareFoot: float | None = None
    medianPricePerSquareFoot: float | None = None
    inventory: int | None = None
    newListings: int | None = None


class MarketStats(BaseModel):
    """Aggregate market statistics for a zip code."""

    model_config = {"populate_by_name": True, "extra": "allow"}

    zipCode: str | None = None
    city: str | None = None
    state: str | None = None
    county: str | None = None
    saleData: list[MarketStatEntry] | None = None
    rentalData: list[MarketStatEntry] | None = None
