"""
WienerNetze Smartmeter sensor platform
"""
import collections.abc
from datetime import timedelta
from typing import Optional

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from homeassistant import core, config_entries
from homeassistant.components.sensor import (
    PLATFORM_SCHEMA
)
from homeassistant.helpers.typing import (
    ConfigType,
    DiscoveryInfoType,
)

from .AsyncSmartmeter import AsyncSmartmeter
from .const import (
    CONF_API_KEY,
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_CLIENT_OPTIONS,
    CONF_FETCH_INTERVAL,
    CONF_ZAEHLPUNKTE,
    DEFAULT_FETCH_INTERVAL,
    DOMAIN,
)
from .wnsm_sensor import WNSMSensor

# Fallback time between updates; the entity's own update_interval (driven by
# the configured fetch interval) takes precedence.
SCAN_INTERVAL = timedelta(hours=DEFAULT_FETCH_INTERVAL)

CLIENT_OPTIONS = CONF_CLIENT_OPTIONS

INTEGRATION_OPTIONS = (*CLIENT_OPTIONS, CONF_FETCH_INTERVAL)

CREDENTIALS_SCHEMA = {
    vol.Required(CONF_CLIENT_ID): cv.string,
    vol.Required(CONF_CLIENT_SECRET): cv.string,
    vol.Required(CONF_API_KEY): cv.string,
    **{
        vol.Optional(option): cv.positive_int
        for option in CLIENT_OPTIONS
    },
    # How often, in hours, to fetch new data for the sensor and the dashboard.
    vol.Optional(CONF_FETCH_INTERVAL): vol.All(cv.positive_int, vol.Range(min=1)),
    # Optional list of zaehlpunkt numbers to create sensors for; when omitted,
    # all zaehlpunkte registered in the user profile are used.
    vol.Optional(CONF_ZAEHLPUNKTE): vol.All(cv.ensure_list, [cv.string]),
}

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend(CREDENTIALS_SCHEMA)


def _credentials(config: dict) -> dict:
    return {
        CONF_CLIENT_ID: config[CONF_CLIENT_ID],
        CONF_CLIENT_SECRET: config[CONF_CLIENT_SECRET],
        CONF_API_KEY: config[CONF_API_KEY],
    }


def _options(config: dict) -> dict:
    """Return the tunables of the integration, as far as they are configured."""
    return {option: config[option] for option in INTEGRATION_OPTIONS if option in config}


async def async_setup_entry(
    hass: core.HomeAssistant,
    config_entry: config_entries.ConfigEntry,
    async_add_entities,
):
    """Setup sensors from a config entry created in the integrations UI."""
    config = hass.data[DOMAIN][config_entry.entry_id]
    credentials = _credentials(config)
    options = _options(config)
    wnsm_sensors = [
        WNSMSensor(credentials, zp["zaehlpunktnummer"], options)
        for zp in config[CONF_ZAEHLPUNKTE]
    ]
    async_add_entities(wnsm_sensors, update_before_add=True)


async def async_setup_platform(
    hass: core.HomeAssistant,
    config: ConfigType,
    async_add_entities: collections.abc.Callable,
    discovery_info: Optional[
        DiscoveryInfoType
    ] = None,  # pylint: disable=unused-argument
) -> None:
    """Set up the sensor platform by adding it into configuration.yaml"""
    credentials = _credentials(config)
    options = _options(config)
    zaehlpunkte = config.get(CONF_ZAEHLPUNKTE)
    if not zaehlpunkte:
        # Discover the zaehlpunkte of the user profile
        zaehlpunkte = [
            zp["zaehlpunktnummer"]
            for zp in await AsyncSmartmeter(hass, credentials, options).get_anlagendaten()
            if AsyncSmartmeter.is_active(zp)
        ]
    wnsm_sensors = [
        WNSMSensor(credentials, zaehlpunkt, options)
        for zaehlpunkt in zaehlpunkte
    ]
    async_add_entities(wnsm_sensors, update_before_add=True)
