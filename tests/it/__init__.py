"""Shared fixtures for the Wiener Netze Smart Meter API.

The response shapes follow the official Wiener Netze Smart Meter API as it is
wrapped by `wiener-netze-smart-meter-api`
(https://api.wstw.at/gateway/WN_SMART_METER_API/1.0/).
"""
import os
import sys
import datetime as dt

# necessary for pytest-cov to measure coverage
myPath = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, myPath + "/../../custom_components")

API_DATE_FORMAT = "%Y-%m-%d"
API_DATETIME_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"

ZAEHLPUNKT = "AT074000000000000000000000000"
ZAEHLWERK_CONSUMPTION = "1-1:1.9.0"
ZAEHLWERK_METER_READING = "1-1:1.8.0"


def _dt_string(timestamp: dt.datetime) -> str:
    return timestamp.astimezone(dt.timezone.utc).strftime(API_DATETIME_FORMAT)


def zaehlpunkt(zaehlpunktnummer: str = ZAEHLPUNKT, *, active: bool = True, **extra) -> dict:
    """One zaehlpunkt entry as returned by the `zaehlpunkte` endpoint."""
    return {
        "zaehlpunktnummer": zaehlpunktnummer,
        "zaehlpunktKurzbeschreibung": "KWh Zählpunkt",
        "zaehlpunktAnlagennummer": "1",
        "zaehlpunktAnlagennummerMuster": "01234567890123456789012345678",
        "zaehlpunktAnlagentyperadio": "1",
        "zaehlpunktIstauswahl": False,
        "isActive": active,
        "created": "2019-01-01",
        "modified": "2020-01-01",
        "freemiumServices": "10001001",
        **extra,
    }


def zaehlpunkte_response(zps=None) -> dict:
    """The (wrapped) response of the `zaehlpunkte` endpoint."""
    return {
        "created": "2019-01-01",
        "modified": "2020-01-01",
        "zaehlpunkte": list(zps or [zaehlpunkt()]),
    }


def messwerte_value(
        timestamp: dt.datetime,
        wert: float,
        *,
        quality: str = "VAL",
        unit: str = "WH",
) -> dict:
    """One measured value of a `messwerte` response."""
    return {
        "zeitVon": _dt_string(timestamp),
        "zeitBis": _dt_string(timestamp),
        "messwert": wert,
        "qualitaet": quality,
        "einheit": unit,
    }


def messwerte_response(
        zaehlpunktnummer: str = ZAEHLPUNKT,
        obis_code: str = ZAEHLWERK_CONSUMPTION,
        values=None,
        unit: str = "WH",
) -> dict:
    """A `messwerte` response for a single zaehlpunkt."""
    return {
        "zaehlpunkt": zaehlpunktnummer,
        "zaehlwerke": [
            {
                "zaehlpunkt": zaehlpunktnummer,
                "obisCode": obis_code,
                "einheit": unit,
                "messwerte": list(values or []),
            }
        ],
    }
