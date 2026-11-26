"""
Setting up config flow for homeassistant
"""
import logging
from typing import Any, Optional

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from functools import partial

from .api import (
    WNAPIClient,
    WNAPIAuthenticationError,
    WNAPIError,
    WNAPIRequestError,
)
from .const import (
    CONF_API_KEY,
    CONF_CLIENT_CONSTRUCTOR_KEYS,
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_ZAEHLPUNKTE,
    CONF_FETCH_INTERVAL,
    CONF_MAX_RETRIES,
    CONF_RETRY_DELAY,
    CONF_TIMEOUT,
    CONF_CHUNK_DAYS,
    DEFAULT_FETCH_INTERVAL,
    DEFAULT_OPTIONS,
    DOMAIN,
)
from .utils import extract_zaehlpunkte

_LOGGER = logging.getLogger(__name__)

# Optional tuning of the API client; defaults keep the behaviour predictable
# for users migrating from the previous username/password configuration.
CLIENT_OPTIONS_SCHEMA = {
    vol.Optional(
        CONF_MAX_RETRIES, default=DEFAULT_OPTIONS[CONF_MAX_RETRIES]
    ): cv.positive_int,
    vol.Optional(
        CONF_RETRY_DELAY, default=DEFAULT_OPTIONS[CONF_RETRY_DELAY]
    ): cv.positive_int,
    vol.Optional(
        CONF_TIMEOUT, default=DEFAULT_OPTIONS[CONF_TIMEOUT]
    ): cv.positive_int,
    vol.Optional(
        CONF_CHUNK_DAYS, default=DEFAULT_OPTIONS[CONF_CHUNK_DAYS]
    ): vol.All(cv.positive_int, vol.Range(min=2)),
}

# How often to fetch new data for the sensor and the energy dashboard.
FETCH_INTERVAL_SCHEMA = {
    vol.Optional(
        CONF_FETCH_INTERVAL, default=DEFAULT_FETCH_INTERVAL
    ): vol.All(cv.positive_int, vol.Range(min=1)),
}

AUTH_SCHEMA = vol.Schema(
    {
        # Credentials of the Smart Meter portal (client ID and secret) plus the
        # API key of the application created at the Wiener Stadtwerke developer
        # portal. See the README for how to obtain them.
        vol.Required(CONF_CLIENT_ID): cv.string,
        vol.Required(CONF_CLIENT_SECRET): cv.string,
        vol.Required(CONF_API_KEY): cv.string,
        **CLIENT_OPTIONS_SCHEMA,
        **FETCH_INTERVAL_SCHEMA,
    }
)


class WienerNetzeSmartMeterCustomConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Wiener Netze Smartmeter config flow"""

    data: Optional[dict[str, Any]]

    async def validate_auth(self, credentials: dict) -> list[dict]:
        """
        Validates the API credentials for the smartmeter by querying its
        zaehlpunkte. Raises a WNAPIAuthenticationError if they are invalid.
        """
        # Only hand the options the client accepts to its constructor; `chunk_days`
        # belongs to the query methods, not to the client.
        client = await self.hass.async_add_executor_job(
            partial(
                WNAPIClient,
                **{
                    key: value
                    for key, value in credentials.items()
                    if key in CONF_CLIENT_CONSTRUCTOR_KEYS
                },
            )
        )
        zaehlpunkte = await self.hass.async_add_executor_job(client.get_anlagendaten)
        return extract_zaehlpunkte(zaehlpunkte)

    async def async_step_user(self, user_input: Optional[dict[str, Any]] = None):
        """Invoked when a user initiates a flow via the user interface."""
        errors: dict[str, str] = {}
        zaehlpunkte = []
        if user_input is not None:
            try:
                zaehlpunkte = await self.validate_auth(user_input)
            except WNAPIAuthenticationError as exception:
                _LOGGER.error("Invalid Wiener Netze Smart Meter API credentials")
                _LOGGER.exception(exception)
                errors["base"] = "auth"
            except (WNAPIRequestError, TimeoutError) as exception:
                _LOGGER.error("Unable to reach the Wiener Netze Smart Meter API")
                _LOGGER.exception(exception)
                errors["base"] = "connection_error"
            except WNAPIError as exception:
                _LOGGER.error("Error using the Wiener Netze Smart Meter API")
                _LOGGER.exception(exception)
                errors["base"] = "connection_error"
            except Exception as exception:  # noqa: broad-except pylint: disable=broad-except
                # Never abort the flow, HA would report "Invalid handler specified"
                _LOGGER.exception("Unexpected error while validating the API credentials")
                errors["base"] = "unknown"
            if not errors and not zaehlpunkte:
                errors["base"] = "no_zaehlpunkte"
            if not errors:
                # Input is valid, set data. The UI always submits the schema
                # defaults, but keep the fetch interval self-describing just in case.
                self.data = dict(user_input)
                self.data.setdefault(CONF_FETCH_INTERVAL, DEFAULT_FETCH_INTERVAL)
                self.data[CONF_ZAEHLPUNKTE] = [
                    # only create active zaehlpunkte, as inactive ones can appear in old contracts
                    zp for zp in zaehlpunkte
                    if zp.get("isActive", True)
                ]
                # User is done authenticating, create entry
                return self.async_create_entry(
                    title="Wiener Netze Smartmeter", data=self.data
                )

        return self.async_show_form(
            step_id="user", data_schema=AUTH_SCHEMA, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        return WienerNetzeSmartMeterOptionsFlow(config_entry)


class WienerNetzeSmartMeterOptionsFlow(config_entries.OptionsFlowWithConfigEntry):
    """Change how often new data is fetched, without re-authenticating."""

    async def async_step_init(self, user_input: Optional[dict[str, Any]] = None):
        if user_input is not None:
            # The entry is reloaded after the options are written, so the new
            # interval applies to the sensor update and the dashboard import.
            return self.async_create_entry(data=user_input)

        current = {**self.config_entry.data, **self.config_entry.options}
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_FETCH_INTERVAL,
                    default=current.get(CONF_FETCH_INTERVAL, DEFAULT_FETCH_INTERVAL),
                ): vol.All(cv.positive_int, vol.Range(min=1)),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
