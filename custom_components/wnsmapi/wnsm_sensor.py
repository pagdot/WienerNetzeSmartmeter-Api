import logging
from datetime import datetime, timedelta
from typing import Any, Optional

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorStateClass,
    ENTITY_ID_FORMAT
)
from homeassistant.components.sensor import SensorEntity
from homeassistant.const import UnitOfEnergy
from homeassistant.util import slugify

from .AsyncSmartmeter import AsyncSmartmeter
from .api import WNAPIError
from .api.constants import ValueType
from .const import CONF_FETCH_INTERVAL, DEFAULT_FETCH_INTERVAL
from .importer import Importer
from .utils import before, today

_LOGGER = logging.getLogger(__name__)


class WNSMSensor(SensorEntity):
    """
    Representation of a Wiener Smartmeter sensor
    for measuring total increasing energy consumption for a specific zaehlpunkt
    """

    def _icon(self) -> str:
        return "mdi:flash"

    def __init__(self, credentials: dict, zaehlpunkt: str, client_options: dict = None) -> None:
        super().__init__()
        self.credentials = credentials
        self.zaehlpunkt = zaehlpunkt
        # Not called 'options': Home Assistant uses 'options' for the possible
        # values of an enum sensor and refuses any other device class.
        self.client_options = client_options

        self._attr_native_value: int | float | None = 0
        self._attr_extra_state_attributes = {}
        self._attr_name = zaehlpunkt
        self._attr_icon = self._icon()
        self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        self._attr_device_class = SensorDeviceClass.ENERGY
        self._attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

        self.attrs: dict[str, Any] = {}
        self._name: str = zaehlpunkt
        self._available: bool = True
        self._updatets: str | None = None
        self.fetch_interval_hours = float((client_options or {}).get(CONF_FETCH_INTERVAL, DEFAULT_FETCH_INTERVAL))
        # Per-entity scan interval, so a user configured fetch interval (changed
        # via the options flow, which reloads the entry) applies to the sensor
        # state and to the energy dashboard import alike.
        self._attr_update_interval = timedelta(hours=self.fetch_interval_hours)

    @property
    def get_state(self) -> Optional[str]:
        return f"{self._attr_native_value:.3f}"

    @property
    def _id(self):
        return ENTITY_ID_FORMAT.format(slugify(self._name).lower())

    @property
    def icon(self) -> str:
        return self._attr_icon

    @property
    def name(self) -> str:
        """Return the name of the entity."""
        return self._name

    @property
    def unique_id(self) -> str:
        """Return the unique ID of the entity."""
        return self.zaehlpunkt

    @property
    def available(self) -> bool:
        """Return True if entity is available."""
        return self._available

    def granularity(self) -> ValueType:
        return ValueType.from_str(self._attr_extra_state_attributes.get("granularity", "QUARTER_HOUR"))

    async def async_update(self):
        """
        update sensor
        """
        try:
            async_smartmeter = AsyncSmartmeter(self.hass, self.credentials, self.client_options)
            await async_smartmeter.login()
            zaehlpunkt_response = await async_smartmeter.get_zaehlpunkt(self.zaehlpunkt)
            self._attr_extra_state_attributes = zaehlpunkt_response

            if async_smartmeter.is_active(zaehlpunkt_response):
                # Since the update is not exactly at midnight, both yesterday and the day before are tried
                # to make sure a meter reading is returned
                meter_reading = None
                for reading_date in [before(today(), 1), before(today(), 2)]:
                    reading = await async_smartmeter.get_meter_reading(
                        self.zaehlpunkt, reading_date, datetime.now()
                    )
                    if reading is not None:
                        meter_reading = reading
                self._attr_native_value = meter_reading
                importer = Importer(
                    self.hass,
                    async_smartmeter,
                    self.zaehlpunkt,
                    self.unit_of_measurement,
                    self.granularity(),
                    self.fetch_interval_hours,
                )
                await importer.async_import()
            self._available = True
            self._updatets = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        except TimeoutError as e:
            self._available = False
            _LOGGER.warning(
                "Error retrieving data from smart meter api - Timeout: %s" % e)
        except (RuntimeError, WNAPIError, ValueError, NotImplementedError) as e:
            self._available = False
            _LOGGER.exception(
                "Error retrieving data from smart meter api - Error: %s" % e)
