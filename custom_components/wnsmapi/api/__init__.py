"""Wiener Netze Smart Meter API access.

This integration no longer re-implements the login of the Wiener Netze smart
meter web portal (which is prone to captchas, rate limiting and portal updates).
It talks to the **official** Wiener Netze Smart Meter API that Wiener Stadtwerke
publishes on their [developer portal](https://api-portal.wienerstadtwerke.at/)
through the `wiener-netze-smart-meter-api` Python wrapper, which is re-exported
here together with the exceptions it raises.

Usage:
    from .api import WNAPIClient, WNAPIError
"""

from wiener_netze_smart_meter_api import WNAPIClient
from wiener_netze_smart_meter_api.exceptions import (
    WNAPIAuthenticationError,
    WNAPIError,
    WNAPIRequestError,
)

__all__ = [
    "WNAPIClient",
    "WNAPIAuthenticationError",
    "WNAPIError",
    "WNAPIRequestError",
]
