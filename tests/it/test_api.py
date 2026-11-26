"""Tests for the Wiener Netze Smart Meter API layer (re-exports and normalization)."""
from datetime import datetime, timezone

import pytest

from it import (  # noqa: E402
    ZAEHLPUNKT,
    ZAEHLWERK_CONSUMPTION,
    ZAEHLWERK_METER_READING,
    messwerte_response,
    messwerte_value,
    zaehlpunkt,
    zaehlpunkte_response,
)
from wnsmapi.api import (  # noqa: E402
    WNAPIClient,
    WNAPIAuthenticationError,
    WNAPIError,
    WNAPIRequestError,
)
from wnsmapi.api.constants import (  # noqa: E402
    VALID_OBIS_CODES,
    ValueType,
)
from wnsmapi.utils import (  # noqa: E402
    extract_zaehlpunkte,
    latest_value,
    pick_zaehlwerk,
    unit_factor,
)


def test_api_reexports_the_official_client_and_its_errors():
    assert WNAPIAuthenticationError in WNAPIError.__subclasses__()
    assert WNAPIRequestError in WNAPIError.__subclasses__()
    with pytest.raises(WNAPIError):
        raise WNAPIAuthenticationError("unauthorized")
    # The client must be constructable from the credentials the config flow stores
    client = WNAPIClient(
        client_id="id", client_secret="secret", api_key="key",
        max_retries=1, retry_delay=0, timeout=1,
    )
    assert callable(client.get_anlagendaten)
    assert callable(client.get_quarter_hour_values)
    assert callable(client.get_daily_values)
    assert callable(client.get_meter_readings)


@pytest.mark.parametrize(("label", "expected"), [
    pytest.param("QUARTER_HOUR", ValueType.QUARTER_HOUR, id="quarter_hour"),
    pytest.param("quarter_hour", ValueType.QUARTER_HOUR, id="lower case"),
    pytest.param("quarter-hour", ValueType.QUARTER_HOUR, id="hyphen"),
    pytest.param("DAY", ValueType.DAY, id="day"),
    pytest.param("METER_READ", ValueType.METER_READ, id="meter reading"),
])
def test_value_type_from_str(label, expected):
    assert ValueType.from_str(label) is expected


@pytest.mark.parametrize("label", ["WEEK", "hour", None])
def test_value_type_from_str_rejects_unknown_labels(label):
    with pytest.raises(NotImplementedError):
        ValueType.from_str(label)


def test_valid_obis_codes_contains_meter_reading_and_measured_values():
    assert ZAEHLWERK_CONSUMPTION in VALID_OBIS_CODES
    assert ZAEHLWERK_METER_READING in VALID_OBIS_CODES


def test_extract_zaehlpunkte_wraps_the_list_of_the_response():
    assert extract_zaehlpunkte(zaehlpunkte_response()) == [zaehlpunkt()]


def test_extract_zaehlpunkte_accepts_a_bare_list():
    assert extract_zaehlpunkte([zaehlpunkt("AT1"), zaehlpunkt("AT2")]) == [
        {**zaehlpunkt("AT1"), "zaehlpunktnummer": "AT1"},
        {**zaehlpunkt("AT2"), "zaehlpunktnummer": "AT2"},
    ]


def test_extract_zaehlpunkte_accepts_a_single_zaehlpunkt_detail():
    assert extract_zaehlpunkte(zaehlpunkt("AT1")) == [{**zaehlpunkt("AT1"), "zaehlpunktnummer": "AT1"}]


def test_extract_zaehlpunkte_canonicalizes_alternative_keys():
    assert extract_zaehlpunkte({"zaehlpunkte": [{"zaehlpunkt": "AT1"}, {"id": "AT2"}]}) == [
        {"zaehlpunkt": "AT1", "zaehlpunktnummer": "AT1"},
        {"id": "AT2", "zaehlpunktnummer": "AT2"},
    ]


def test_extract_zaehlpunkte_flattens_contracts():
    """Zaehlpunkte may be nested within the contracts of a user profile."""
    assert extract_zaehlpunkte(
        {"contracts": [{"zaehlpunkte": [zaehlpunkt("AT1")]}]}
    ) == [{**zaehlpunkt("AT1"), "zaehlpunktnummer": "AT1"}]


def test_extract_zaehlpunkte_ignores_entries_without_meter_number():
    assert extract_zaehlpunkte({"zaehlpunkte": [{"isActive": True}, "garbage"]}) == []
    assert extract_zaehlpunkte(None) == []


def test_pick_zaehlwerk_prefers_a_supported_obis_code():
    response = messwerte_response(values=[messwerte_value(datetime(2024, 1, 1, tzinfo=timezone.utc), 1000)])
    assert pick_zaehlwerk(response, ZAEHLPUNKT) == {
        "zaehlpunkt": ZAEHLPUNKT,
        "obisCode": ZAEHLWERK_CONSUMPTION,
        "unitOfMeasurement": "WH",
        "messwerte": response["zaehlwerke"][0]["messwerte"],
    }


def test_pick_zaehlwerk_selects_the_requested_zaehlpunkt():
    response = [messwerte_response("AT2", values=[]), messwerte_response("AT1", values=[])]
    assert pick_zaehlwerk(response, "AT1")["zaehlpunkt"] == "AT1"


def test_pick_zaehlwerk_ignores_unsupported_obis_codes():
    response = messwerte_response(obis_code="1-1:3.9.0", values=[messwerte_value(datetime(2024, 1, 1), 1000)])
    assert pick_zaehlwerk(response, ZAEHLPUNKT) == {
        "zaehlpunkt": ZAEHLPUNKT, "obisCode": None, "unitOfMeasurement": None, "messwerte": [],
    }


def test_pick_zaehlwerk_limits_the_search_to_supported_obis_codes():
    response = [
        messwerte_response(ZAEHLPUNKT, obis_code=ZAEHLWERK_METER_READING, values=[messwerte_value(datetime(2024, 1, 1), 12345)]),
    ]
    assert pick_zaehlwerk(response, ZAEHLPUNKT, obis_codes={ZAEHLWERK_METER_READING})["obisCode"] == ZAEHLWERK_METER_READING
    assert pick_zaehlwerk(response, ZAEHLPUNKT, obis_codes={ZAEHLWERK_CONSUMPTION})["obisCode"] is None


def test_pick_zaehlwerk_sorts_measured_values_chronologically():
    late = messwerte_value(datetime(2024, 1, 2, 10, tzinfo=timezone.utc), 20)
    early = messwerte_value(datetime(2024, 1, 1, 10, tzinfo=timezone.utc), 10)
    normalized = pick_zaehlwerk(messwerte_response(values=[late, early]), ZAEHLPUNKT)
    assert [wert["messwert"] for wert in normalized["messwerte"]] == [10, 20]


def test_pick_zaehlwerk_falls_back_to_the_per_value_unit():
    response = {
        "zaehlpunkt": ZAEHLPUNKT,
        "zaehlwerke": [{"obisCode": ZAEHLWERK_CONSUMPTION, "messwerte": [messwerte_value(datetime(2024, 1, 1), 1)]}],
    }
    assert pick_zaehlwerk(response, ZAEHLPUNKT)["unitOfMeasurement"] == "WH"


def test_pick_zaehlwerk_returns_an_empty_result_for_empty_responses():
    for response in ({}, [], None, "nope"):
        assert pick_zaehlwerk(response, "AT1") == {
            "zaehlpunkt": "AT1", "obisCode": None, "unitOfMeasurement": None, "messwerte": [],
        }


def test_latest_value_returns_the_newest_value():
    messwerte = [
        messwerte_value(datetime(2024, 1, 1, 10, tzinfo=timezone.utc), 10),
        messwerte_value(datetime(2024, 1, 2, 10, tzinfo=timezone.utc), 20),
    ]
    assert latest_value(messwerte) == (20, "WH")


def test_latest_value_skips_values_without_reading():
    messwerte = [
        messwerte_value(datetime(2024, 1, 1, 10, tzinfo=timezone.utc), 10),
        {"zeitVon": "2024-01-02T10:00:00.000Z", "messwert": None},
    ]
    assert latest_value(messwerte) == (10, "WH")
    assert latest_value([]) == (None, None)


@pytest.mark.parametrize(("unit", "expected"), [
    pytest.param("WH", 1e-3, id="watt hours"),
    pytest.param("KWH", 1.0, id="kilowatt hours"),
])
def test_unit_factor_converts_to_kwh(unit, expected):
    assert unit_factor(unit) == expected


@pytest.mark.parametrize("unit", ["MWH", None, ""])
def test_unit_factor_rejects_unknown_units(unit):
    with pytest.raises(NotImplementedError):
        unit_factor(unit)
