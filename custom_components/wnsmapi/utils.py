"""
Utility functions and convenience methods to avoid boilerplate
"""
from __future__ import annotations
from functools import reduce
from datetime import timezone, timedelta, datetime
import logging
from typing import Optional

from .api.constants import OBIS_PREFERENCE, VALID_OBIS_CODES

_LOGGER = logging.getLogger(__name__)

# Measured values are reported in the unit given by "einheit"; the integration
# works in kWh (the unit of the sensor and of the imported statistics).
UNIT_FACTORS = {"WH": 1e-3, "KWH": 1.0}


def unit_factor(unit: Optional[str]) -> float:
    """Return the factor converting a measured value into kWh."""
    if unit not in UNIT_FACTORS:
        raise NotImplementedError(f'Unit "{unit}" is not yet implemented. Please report!')
    return UNIT_FACTORS[unit]


def today(tz: Optional[timezone] = None) -> datetime:
    """
    today's timestamp (start of day)
    """
    return datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0)


def before(timestamp: Optional[datetime] = None, days=1) -> datetime:
    """
    subtract {days} days from given datetime (default: 1)
    """
    if timestamp is None:
        timestamp = today()
    return timestamp - timedelta(days=days)


def strint(string: str) -> Optional[int]:
    """
    convenience function for easily convert None-able str to in
    """
    if string is not None and string.isdigit():
        return int(string)
    return string


def is_valid_access(data: list | dict, accessor: str | int) -> bool:
    """
    convenience function for double-checking if attribute of list or dict can be accessed
    """
    if isinstance(accessor, int) and isinstance(data, list):
        return accessor < len(data)
    if isinstance(accessor, str) and isinstance(data, dict):
        return accessor in data
    else:
        return False


def dict_path(path: str, dictionary: dict) -> Optional[str]:
    """
    convenience function for accessing nested attributes within a dict
    """
    try:
        return reduce(
            lambda acc, i: acc[i] if is_valid_access(acc, i) else None,
            [strint(s) for s in path.split(".")],
            dictionary,
        )
    except KeyError as exception:
        logging.warning("Could not find key '%s' in response", exception.args[0])
    except Exception as exception:  # pylint: disable=broad-except
        logging.exception(exception)
    return None


def safeget(dct, *keys, default=None):
    for key in keys:
        try:
            dct = dct[key]
        except KeyError:
            return default
    return dct


def translate_dict(
        dictionary: dict, attrs_list: list[tuple[str, str]]
) -> dict[str, str]:
    """
    Given a response dictionary and an attribute mapping (with nested accessors separated by '.')
    returns a dictionary including all "picked" attributes addressed by attrs_list
    """
    result = {}
    for src, destination in attrs_list:
        value = dict_path(src, dictionary)
        result[destination] = value
    return result


def extract_zaehlpunkte(response) -> list[dict]:
    """Normalize the response of the 'zaehlpunkte' endpoint into a flat list.

    The API answers either a bare list of contracts/zaehlpunkte, an object
    wrapping the list under 'zaehlpunkte', or - when a single zaehlpunkt was
    requested - the details of that single zaehlpunkt. Every entry is
    canonicalized so that the meter number is always available as
    'zaehlpunktnummer'.
    """
    if isinstance(response, dict):
        # Zaehlpunkte may be wrapped in the response or nested in the contracts of a profile
        entries = response.get("zaehlpunkte", response.get("contracts", response))
        if isinstance(entries, dict):
            entries = [entries]
        elif not isinstance(entries, list):
            entries = []
    elif isinstance(response, list):
        entries = response
    else:
        entries = []

    result = []
    for contract in entries:
        # Contracts (as returned by the web portal API) nest their zaehlpunkte
        if isinstance(contract, dict) and "zaehlpunkte" in contract \
                and isinstance(contract["zaehlpunkte"], list):
            meters = contract["zaehlpunkte"]
        else:
            meters = [contract]
        for meter in meters:
            if not isinstance(meter, dict):
                continue
            number = meter.get("zaehlpunktnummer") or meter.get("zaehlpunkt") or meter.get("id")
            if not number:
                _LOGGER.debug("Ignoring entry without zaehlpunktnummer: %s", meter)
                continue
            result.append({**meter, "zaehlpunktnummer": number})
    return result


def pick_zaehlwerk(
        response,
        zaehlpunkt: Optional[str] = None,
        obis_codes: Optional[set] = None,
) -> dict:
    """Select the zaehlwerk with a supported OBIS code from a messwerte response.

    Args:
        response (dict | list[dict]): raw response of one of the messwerte
            endpoints, either a single zaehlpunkt or a list of them.
        zaehlpunkt (str, optional): restrict the search to this zaehlpunkt.
        obis_codes (sequence, optional): accepted OBIS codes, defaults to
            VALID_OBIS_CODES.

    Returns:
        dict: normalized as
            {"zaehlpunkt", "obisCode", "unitOfMeasurement", "messwerte"}
            with "unitOfMeasurement" set to None and "messwerte" empty when the
            response does not contain any usable measured value.
    """
    obis_codes = obis_codes or VALID_OBIS_CODES
    meters = response if isinstance(response, list) else [response]

    for meter in meters:
        if not isinstance(meter, dict):
            continue
        number = meter.get("zaehlpunkt") or meter.get("zaehlpunktnummer")
        if zaehlpunkt is not None and number is not None and number != zaehlpunkt:
            continue

        zaehlwerke = meter.get("zaehlwerke") or []
        valid = [zw for zw in zaehlwerke if isinstance(zw, dict) and zw.get("obisCode") in obis_codes]
        if not valid:
            if zaehlwerke:
                _LOGGER.debug(
                    "No supported OBIS code found for %s: %s",
                    number,
                    [zw.get("obisCode") for zw in zaehlwerke],
                )
            continue
        # Keep a deterministic choice when a response carries several valid
        # zaehlwerke (e.g. both the meter reading and measured values).
        valid.sort(key=lambda zw: OBIS_PREFERENCE.index(zw["obisCode"])
                   if zw["obisCode"] in OBIS_PREFERENCE else len(OBIS_PREFERENCE))
        if len(valid) > 1:
            _LOGGER.debug(
                "Multiple supported OBIS codes found for %s: %s. Using %s.",
                number,
                [zw.get("obisCode") for zw in valid],
                valid[0]["obisCode"],
            )

        zaehlwerk = valid[0]
        messwerte = [wert for wert in (zaehlwerk.get("messwerte") or []) if isinstance(wert, dict)]
        # Measured values are chronologically ordered; sort defensively so that
        # later consumers can rely on it (ISO-8601 timestamps sort as strings).
        messwerte.sort(key=lambda wert: str(wert.get("zeitVon") or wert.get("zeitBis") or ""))

        unit = zaehlwerk.get("einheit") or (messwerte[0].get("einheit") if messwerte else None)
        return {
            "zaehlpunkt": number or zaehlpunkt,
            "obisCode": zaehlwerk.get("obisCode"),
            "unitOfMeasurement": unit,
            "messwerte": messwerte,
        }

    return {"zaehlpunkt": zaehlpunkt, "obisCode": None, "unitOfMeasurement": None, "messwerte": []}


def latest_value(messwerte: list[dict]) -> tuple[Optional[float], Optional[str]]:
    """Return the newest measured value (and its unit) of a messwerte list."""
    for wert in reversed(messwerte):
        value = wert.get("messwert", wert.get("wert"))
        if value is not None:
            return value, wert.get("einheit")
    return None, None
