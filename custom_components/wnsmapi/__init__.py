"""Set up the Wiener Netze SmartMeter Integration component."""
from homeassistant import core, config_entries

from .const import DOMAIN


async def async_setup_entry(
        hass: core.HomeAssistant,
        entry: config_entries.ConfigEntry
) -> bool:
    """Set up platform from a ConfigEntry."""
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {**entry.data, **entry.options}

    # A changed fetch interval must reach the sensors' update intervals and the
    # importer, so reload the entry when its options are updated.
    entry.async_on_unload(entry.add_update_listener(_async_update_entry))

    # Forward the setup to the sensor platform.
    await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])

    return True


async def _async_update_entry(hass: core.HomeAssistant, entry: config_entries.ConfigEntry):
    """Reload the entry when its options changed."""
    hass.data[DOMAIN][entry.entry_id] = {**entry.data, **entry.options}
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: core.HomeAssistant, entry: config_entries.ConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, ["sensor"])
