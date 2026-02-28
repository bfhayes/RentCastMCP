"""RentCast API client using httpx."""

from __future__ import annotations

import logging
import sys
from typing import Any

import httpx

from rentcast_mcp.config import Config
from rentcast_mcp.models import (
    MarketStats,
    PropertyRecord,
    RentEstimate,
    SaleListing,
    ValueEstimate,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("rentcast-client")


class RentCastAPIError(Exception):
    """Raised when the RentCast API returns an error."""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        self.message = message
        super().__init__(f"HTTP {status_code}: {message}")


class RentCastClient:
    """Async HTTP client for the RentCast API.

    Tracks API call count per session and warns when approaching rate limits.
    """

    def __init__(self, config: Config) -> None:
        self._config = config
        self._call_count = 0
        self._client: httpx.AsyncClient | None = None

    @property
    def call_count(self) -> int:
        return self._call_count

    @property
    def calls_remaining(self) -> int:
        return max(0, self._config.FREE_TIER_LIMIT - self._call_count)

    def _rate_limit_warning(self) -> str:
        """Return a warning string if approaching the rate limit, else empty string."""
        remaining = self.calls_remaining
        if remaining <= 10:
            return f"\n[WARNING: {remaining} API calls remaining this month out of {self._config.FREE_TIER_LIMIT}]"
        return ""

    async def _ensure_client(self) -> httpx.AsyncClient:
        """Lazily create the httpx client."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self._config.BASE_URL,
                headers={
                    "X-Api-Key": self._config.API_KEY,
                    "Accept": "application/json",
                },
                timeout=httpx.Timeout(self._config.TIMEOUT),
            )
        return self._client

    async def close(self) -> None:
        """Close the underlying httpx client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    async def _request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> tuple[Any, dict[str, str]]:
        """Make an API request and return (parsed_json, response_headers).

        Handles error codes and increments the call counter.
        """
        client = await self._ensure_client()
        self._call_count += 1
        logger.info("API call #%d: %s %s params=%s", self._call_count, method, path, params)

        if self._call_count > self._config.FREE_TIER_LIMIT:
            logger.warning("Exceeded free-tier limit of %d calls", self._config.FREE_TIER_LIMIT)

        try:
            response = await client.request(method, path, params=params)
        except httpx.TimeoutException:
            raise RentCastAPIError(0, "Request timed out after 30 seconds. Try again later.")
        except httpx.ConnectError:
            raise RentCastAPIError(0, "Could not connect to the RentCast API. Check your network connection.")
        except httpx.HTTPError as exc:
            raise RentCastAPIError(0, f"HTTP error: {exc}")

        if response.status_code == 401:
            raise RentCastAPIError(401, "Unauthorized. Check your RENTCAST_API_KEY.")
        elif response.status_code == 404:
            raise RentCastAPIError(404, "Resource not found. Check the ID or address provided.")
        elif response.status_code == 429:
            raise RentCastAPIError(429, "Rate limit exceeded. You have used all your API calls for this period.")
        elif response.status_code >= 500:
            raise RentCastAPIError(
                response.status_code,
                f"RentCast server error ({response.status_code}). Try again later.",
            )
        elif response.status_code >= 400:
            body = response.text
            raise RentCastAPIError(response.status_code, f"Bad request: {body}")

        headers = dict(response.headers)
        try:
            data = response.json()
        except Exception:
            data = response.text
        return data, headers

    # ------------------------------------------------------------------
    # Sale Listings
    # ------------------------------------------------------------------

    async def search_sale_listings(
        self, params: dict[str, Any]
    ) -> tuple[list[SaleListing], int | None]:
        """Search for sale listings. Returns (listings, total_count_or_None)."""
        clean_params = {k: v for k, v in params.items() if v is not None}
        clean_params["includeTotalCount"] = "true"
        data, headers = await self._request("GET", "/listings/sale", params=clean_params)

        total_count: int | None = None
        if "x-total-count" in headers:
            try:
                total_count = int(headers["x-total-count"])
            except (ValueError, TypeError):
                pass

        if isinstance(data, list):
            listings = [SaleListing.model_validate(item) for item in data]
        else:
            listings = []
        return listings, total_count

    async def get_sale_listing(self, listing_id: str) -> SaleListing:
        """Get a single sale listing by ID."""
        data, _ = await self._request("GET", f"/listings/sale/{listing_id}")
        return SaleListing.model_validate(data)

    # ------------------------------------------------------------------
    # Property Records
    # ------------------------------------------------------------------

    async def search_properties(
        self, params: dict[str, Any]
    ) -> list[PropertyRecord]:
        """Search property records."""
        clean_params = {k: v for k, v in params.items() if v is not None}
        data, _ = await self._request("GET", "/properties", params=clean_params)
        if isinstance(data, list):
            return [PropertyRecord.model_validate(item) for item in data]
        return []

    async def get_property(self, property_id: str) -> PropertyRecord:
        """Get a single property record by ID."""
        data, _ = await self._request("GET", f"/properties/{property_id}")
        return PropertyRecord.model_validate(data)

    # ------------------------------------------------------------------
    # Value Estimate (AVM)
    # ------------------------------------------------------------------

    async def get_value_estimate(
        self, params: dict[str, Any]
    ) -> ValueEstimate:
        """Get an automated value estimate for a property."""
        clean_params = {k: v for k, v in params.items() if v is not None}
        data, _ = await self._request("GET", "/avm/value", params=clean_params)
        return ValueEstimate.model_validate(data)

    # ------------------------------------------------------------------
    # Rent Estimate
    # ------------------------------------------------------------------

    async def get_rent_estimate(
        self, params: dict[str, Any]
    ) -> RentEstimate:
        """Get a long-term rent estimate for a property."""
        clean_params = {k: v for k, v in params.items() if v is not None}
        data, _ = await self._request("GET", "/avm/rent/long-term", params=clean_params)
        return RentEstimate.model_validate(data)

    # ------------------------------------------------------------------
    # Market Statistics
    # ------------------------------------------------------------------

    async def get_market_stats(
        self, params: dict[str, Any]
    ) -> MarketStats:
        """Get market statistics for a zip code."""
        clean_params = {k: v for k, v in params.items() if v is not None}
        data, _ = await self._request("GET", "/markets", params=clean_params)
        # The API may return a list with one entry or a single object
        if isinstance(data, list) and len(data) > 0:
            return MarketStats.model_validate(data[0])
        elif isinstance(data, dict):
            return MarketStats.model_validate(data)
        else:
            return MarketStats()
