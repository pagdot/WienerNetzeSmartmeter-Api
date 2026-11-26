"""Tests for wnsmapi's plain utility helpers."""
from datetime import datetime

from wnsmapi.utils import (  # noqa: E402
    before,
    dict_path,
    is_valid_access,
    safeget,
    strint,
    today,
    translate_dict,
)

CONSUMPTION_ATTRS = [
    ("zaehlpunkt", "zaehlpunkt"),
    ("zaehlwerke.0.obisCode", "obisCode"),
    ("zaehlwerke.0.einheit", "unitOfMeasurement"),
    ("missing.key", "missing"),
]

PAYLOAD = {
    "zaehlpunkt": "AT074000000000000000000000000",
    "zaehlwerke": [
        {"obisCode": "1-1:1.9.0", "einheit": "WH", "messwerte": []},
    ],
}


def test_translate_dict_picks_nested_and_list_indexed_attributes():
    assert translate_dict(PAYLOAD, CONSUMPTION_ATTRS) == {
        "zaehlpunkt": "AT074000000000000000000000000",
        "obisCode": "1-1:1.9.0",
        "unitOfMeasurement": "WH",
        "missing": None,
    }


def test_dict_path_resolves_list_indices():
    assert dict_path("zaehlwerke.0.obisCode", PAYLOAD) == "1-1:1.9.0"


def test_dict_path_returns_none_for_missing_paths():
    assert dict_path("zaehlwerke.1.obisCode", PAYLOAD) is None
    assert dict_path("nope.nope", PAYLOAD) is None


def test_safeget_returns_default_for_missing_keys():
    assert safeget(PAYLOAD, "zaehlwerke") == PAYLOAD["zaehlwerke"]
    assert safeget(PAYLOAD, "zaehlpunkte", default=[]) == []


def test_is_valid_access_checks_keys_and_indices():
    assert is_valid_access(PAYLOAD, "zaehlpunkt") is True
    assert is_valid_access(PAYLOAD, "zaehlpunkte") is False
    assert is_valid_access([1, 2], 1) is True
    assert is_valid_access([1, 2], 2) is False


def test_strint_converts_digit_strings():
    assert strint("42") == 42
    assert strint("42.0") == "42.0"
    assert strint(None) is None


def test_today_strips_the_time_of_now():
    assert today().hour == 0
    assert today().minute == 0


def test_before_subtracts_days():
    assert before(datetime(2024, 3, 5, 12, 30), 2) == datetime(2024, 3, 3, 12, 30)
    assert before(datetime(2024, 1, 1), 1) == datetime(2023, 12, 31)
