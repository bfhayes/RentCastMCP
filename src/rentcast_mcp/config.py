"""Configuration for the RentCast MCP server."""

import os


class Config:
    """RentCast API configuration loaded from environment variables."""

    API_KEY: str
    BASE_URL: str = "https://api.rentcast.io/v1"
    FREE_TIER_LIMIT: int = 50
    TIMEOUT: int = 30

    def __init__(self) -> None:
        self.API_KEY = os.environ.get("RENTCAST_API_KEY", "")
        if not self.API_KEY:
            raise ValueError(
                "RENTCAST_API_KEY environment variable is required. "
                "Get an API key at https://app.rentcast.io/"
            )
        base = os.environ.get("RENTCAST_BASE_URL", "")
        if base:
            self.BASE_URL = base.rstrip("/")
        timeout_str = os.environ.get("RENTCAST_TIMEOUT", "")
        if timeout_str:
            self.TIMEOUT = int(timeout_str)
        limit_str = os.environ.get("RENTCAST_FREE_TIER_LIMIT", "")
        if limit_str:
            self.FREE_TIER_LIMIT = int(limit_str)


def load_config() -> Config:
    """Load and validate the configuration from environment variables."""
    return Config()
