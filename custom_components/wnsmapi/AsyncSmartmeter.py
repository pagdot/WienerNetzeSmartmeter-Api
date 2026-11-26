"""
Asynchronous access to the Wiener Netze Smart Meter API.

Thin layer around the WNAPIClient of the `wiener-netze-smart-meter-api`
package so that the blocking HTTP requests never run on Home Assistant's
event loop. Responses are normalized here (see `wnsmapi.utils`) so that the
sensors and the importer only ever see one single, stable data shape.
"""
import asyncio
import logging
from datetime import datetime
from datetime import date
from functools import partial

from homeassistant.core import HomeAssistant

from .api import WNAPIClient
from .api.constants import METER_READING_OBIS, ValueType
from .const import (
    CONF_API_KEY,
    CONF_CHUNK_DAYS,
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_MAX_RETRIES,
    CONF_RETRY_DELAY,
    CONF_TIMEOUT,
    DEFAULT_OPTIONS,
)
from .utils import (
    extract_zaehlpunkte,
    latest_value,
    pick_zaehlwerk,
    unit_factor,
)

_LOGGER = logging.getLogger(__name__)

# The API offers one dedicated method per value type, all of them accept
# pagination in order to keep single responses small.
VALUE_TYPE_METHODS = {
    ValueType.METER_READ: "get_meter_readings",
    ValueType.DAY: "get_daily_values",
    ValueType.QUARTER_HOUR: "get_quarter_hour_values",
}

API_DATE_FORMAT = "%Y-%m-%d"


class AsyncSmartmeter:
    """Asynchronous wrapper of the official Wiener Netze Smart Meter API client."""

    def __init__(self, hass: HomeAssistant, credentials: dict, options: dict = None):
        self.hass = hass
        self.credentials = credentials
        self.options = {**DEFAULT_OPTIONS, **(options or {})}
        self.client = None
        self.login_lock = asyncio.Lock()

    def _new_client(self) -> WNAPIClient:
        """Instantiate the API client. Authentication is resolved lazily."""
        return WNAPIClient(
            client_id=self.credentials[CONF_CLIENT_ID],
            client_secret=self.credentials[CONF_CLIENT_SECRET],
            api_key=self.credentials[CONF_API_KEY],
            max_retries=self.options[CONF_MAX_RETRIES],
            retry_delay=self.options[CONF_RETRY_DELAY],
            timeout=self.options[CONF_TIMEOUT],
        )

    async def login(self) -> WNAPIClient:
        """Create the API client once; it fetches its bearer token on demand."""
        async with self.login_lock:
            if self.client is None:
                self.client = await self.hass.async_add_executor_job(self._new_client)
            return self.client

    async def get_anlagendaten(self, zaehlpunkt: str = None) -> list[dict]:
        """Asynchronously get and normalize the 'zaehlpunkte' response."""
        client = await self.login()
        response = await self.hass.async_add_executor_job(
            partial(client.get_anlagendaten, zaehlpunkt)
        )
        return extract_zaehlpunkte(response)

    async def get_zaehlpunkt(self, zaehlpunkt: str) -> dict:
        """Asynchronously get and parse the details of one zaehlpunkt.

        The same zaehlpunkt can be listed under several contracts, e.g. after a
        move or a change of supplier; only one of them is active, so prefer it.
        """
        zaehlpunkte = await self.get_anlagendaten()
        matches = [zp for zp in zaehlpunkte if zp["zaehlpunktnummer"] == zaehlpunkt]
        if not matches:
            raise RuntimeError(f"Zaehlpunkt {zaehlpunkt} not found")
        for zp in matches:
            if self.is_active(zp):
                return zp
        return matches[-1]

    @staticmethod
    def is_active(zaehlpunkt_response: dict) -> bool:
        """
        returns active status of smartmeter, according to zaehlpunkt response
        """
        if not zaehlpunkt_response:
            return False
        return zaehlpunkt_response.get("isActive", True)

    async def get_messwerte(
        self,
        zaehlpunkt: str,
        date_from: datetime | date = None,
        date_until: datetime | date = None,
        granularity: ValueType = ValueType.QUARTER_HOUR,
        paginate: bool = True,
        obis_codes=None,
    ) -> dict:
        """Return measured values, queried in chunks of `chunk_days` days.

        Returns the normalized response
        `{"zaehlpunkt", "obisCode", "unitOfMeasurement", "messwerte"}`,
        where `unitOfMeasurement` is None if the API returned nothing usable.
        """
        getter = getattr(await self.login(), VALUE_TYPE_METHODS[granularity])
        response = await self.hass.async_add_executor_job(
            partial(
                getter,
                zaehlpunkt,
                self._dt_string(date_from),
                self._dt_string(date_until),
                paginate=paginate,
                chunk_days=self.options[CONF_CHUNK_DAYS],
            )
        )
        if response is None:
            _LOGGER.debug("No data returned for %s (%s)", zaehlpunkt, granularity.value)
        return pick_zaehlwerk(response, zaehlpunkt, obis_codes)

    def _dt_string(self, timestamp):
        """Format a datetime/date for the API, leaving None untouched."""
        if timestamp is None:
            return None
        return timestamp.strftime(API_DATE_FORMAT)

    async def get_meter_reading(
        self,
        zaehlpunkt: str,
        date_from: datetime | date,
        date_until: datetime | date,
    ) -> float:
        """Return the newest cumulative meter reading of a zaehlpunkt in kWh."""
        data = await self.get_messwerte(
            zaehlpunkt,
            date_from,
            date_until,
            granularity=ValueType.METER_READ,
            obis_codes=METER_READING_OBIS,
        )
        if not data["messwerte"]:
            _LOGGER.debug("No meter reading available for %s", zaehlpunkt)
            return None
        value, unit = latest_value(data["messwerte"])
        if value is None:
            return None
        return value * unit_factor(data["unitOfMeasurement"] or unit)
