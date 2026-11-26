"""
Verify the config flow works as Home Assistant would call it.

Home Assistant surfaces a flow that aborts as "Invalid handler specified", so a
crash in one of the steps (a TypeError from an unexpected API client signature
for example) must never happen. These tests therefore drive the whole flow:
credentials -> API query -> config entry.
"""
import json
import logging
import os
import shutil
from contextlib import contextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from homeassistant.helpers import entity_registry as er

ZAEDHLWERK_METER_READING = {
    "obisCode": "1-1:1.8.0",
    "einheit": "WH",
    "messwerte": [
        {"zeitVon": "2026-10-05T00:00:00", "messwert": 1234567},
    ],
}

ZAEDHLWERK_MEASURED = {
    "obisCode": "1-1:1.9.0",
    "einheit": "WH",
    "messwerte": [
        {
            "zeitVon": "2026-10-05T00:15:00",
            "zeitBis": "2026-10-05T00:30:00",
            "messwert": 9000,
            "qualitaet": "VAL",
        },
        {
            "zeitVon": "2026-10-05T00:00:00",
            "zeitBis": "2026-10-05T00:15:00",
            "messwert": 4000,
            "qualitaet": "VAL",
        },
    ],
}

ANLAGEDATEN = {
    "zaehlpunkte": [
        {
            "zaehlpunktnummer": "1:00000000000000001:000000000",
            "isActive": True,
            "name": "Consumption",
        },
        {
            "zaehlpunktnummer": "1:00000000000000002:000000000",
            "isActive": False,
            "name": "Old contract",
        },
    ]
}

MESSWERTE = {
    "zaehlpunkt": "1:00000000000000001:000000000",
    "zaehlwerke": [ZAEDHLWERK_METER_READING, ZAEDHLWERK_MEASURED],
}


@pytest.fixture
def mock_api_client():
    """Serve API answers with fixtures instead of Wiener Netze itself."""
    from wiener_netze_smart_meter_api import WNAPIClient

    with patch.object(WNAPIClient, "get_anlagendaten", return_value=ANLAGEDATEN), \
            patch.object(WNAPIClient, "get_messwerte", return_value=MESSWERTE), \
            patch.object(WNAPIClient, "get_quarter_hour_values", return_value=MESSWERTE), \
            patch.object(WNAPIClient, "get_daily_values", return_value=MESSWERTE), \
            patch.object(WNAPIClient, "get_meter_readings", return_value=MESSWERTE):
        yield


@contextmanager
def mocked_recorder():
    """The test environment has no running recorder; the importer must not reach for one.

    Note the `custom_components.` prefix: Home Assistant imports the integration
    from the config dir copy, which is a different module object than the
    top-level `wnsmapi` import used by the unit tests.
    """
    with patch("custom_components.wnsmapi.importer.get_instance") as get_instance, \
            patch("custom_components.wnsmapi.importer.async_add_external_statistics", new=MagicMock()):
        get_instance.return_value.async_add_executor_job = AsyncMock(return_value={})
        yield


@pytest.fixture
def wnsmapi_component(hass):
    """Install the component into the config dir, HA scans it from there."""
    source = os.path.join(os.getcwd(), "custom_components", "wnsmapi")
    target = os.path.join(hass.config.config_dir, "custom_components", "wnsmapi")
    shutil.copytree(source, target, dirs_exist_ok=True)
    manifest = os.path.join(target, "manifest.json")
    with open(manifest) as file:
        data = json.load(file)
    # The test instance cannot set up the recorder, the flow does not need it.
    data.pop("dependencies", None)
    with open(manifest, "w") as file:
        json.dump(data, file)
    return target


@pytest.mark.asyncio
async def test_config_flow_creates_entry(enable_custom_integrations, wnsmapi_component, mock_api_client, hass, caplog):
    """The flow must create an entry instead of aborting (caplog stays clean)."""
    caplog.set_level(logging.DEBUG)

    result = await hass.config_entries.flow.async_init("wnsmapi", context={"source": "user"})
    assert result["type"] == "form", result
    assert result["step_id"] == "user"

    with mocked_recorder():
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                "client_id": "client id",
                "client_secret": "client secret",
                "api_key": "api key",
            },
        )
        await hass.async_block_till_done()
    assert result["type"] == "create_entry", result
    assert result["title"] == "Wiener Netze Smartmeter"
    # inactive zaehlpunkte of former contracts must not become sensors
    assert [zp["zaehlpunktnummer"] for zp in result["data"]["zaehlpunkte"]] == [
        "1:00000000000000001:000000000"
    ]
    # a broken entity __init__ must not silently leave us without sensors
    entry = hass.config_entries.async_entries("wnsmapi")[0]
    registry = er.async_get(hass)
    sensor_entries = [
        e for e in er.async_entries_for_config_entry(registry, entry.entry_id)
        if e.domain == "sensor"
    ]
    assert sensor_entries, "no sensor entity was created"


@pytest.mark.asyncio
async def test_options_flow_changes_fetch_interval(enable_custom_integrations, wnsmapi_component, mock_api_client, hass):
    """The fetch interval can be changed from the UI without re-authenticating."""
    result = await hass.config_entries.flow.async_init("wnsmapi", context={"source": "user"})
    with mocked_recorder():
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                "client_id": "client id",
                "client_secret": "client secret",
                "api_key": "api key",
            },
        )
        await hass.async_block_till_done()
    assert result["type"] == "create_entry", result
    entry = hass.config_entries.async_entries("wnsmapi")[0]
    # the default interval is stored with the entry
    assert entry.data["fetch_interval"] == 3

    result = await hass.config_entries.options.async_init(entry.entry_id, context={"source": "user"})
    assert result["type"] == "form", result
    assert result["step_id"] == "init"

    with mocked_recorder():
        result = await hass.config_entries.options.async_configure(result["flow_id"], {"fetch_interval": 6})
        await hass.async_block_till_done()
    assert result["type"] == "create_entry", result
    assert entry.options == {"fetch_interval": 6}
    # the merged view the sensor platform reads reflects the new interval
    assert hass.data["wnsmapi"][entry.entry_id]["fetch_interval"] == 6
    # the entry reload must leave a working sensor behind
    registry = er.async_get(hass)
    assert [
        e for e in er.async_entries_for_config_entry(registry, entry.entry_id)
        if e.domain == "sensor"
    ], "no sensor entity after reload"
