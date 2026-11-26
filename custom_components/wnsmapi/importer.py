import logging
from collections import defaultdict
from datetime import timedelta, timezone, datetime
from decimal import Decimal
from operator import itemgetter
from typing import Optional

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMetaData
)
from homeassistant.components.recorder.statistics import (
    get_last_statistics, async_add_external_statistics, StatisticMeanType
)
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from homeassistant.util.unit_conversion import EnergyConverter

from .AsyncSmartmeter import AsyncSmartmeter
from .api import WNAPIError
from .api.constants import ValueType
from .const import DEFAULT_FETCH_INTERVAL, DOMAIN
from .utils import unit_factor

_LOGGER = logging.getLogger(__name__)


def _bucket_by_hour(values: list, factor: float, start: datetime) -> dict:
    """Sum measured values into per-hour usage deltas."""
    dates = defaultdict(Decimal)
    last_ts = start
    skipped = 0
    for value in values:
        ts = dt_util.parse_datetime(str(value.get("zeitVon") or ""))
        if ts is None:
            _LOGGER.warning(f"Missing or malformed timestamp in historic data: {value}")
            continue
        if ts.tzinfo is None:
            # The API normally sends UTC with an explicit offset; be defensive
            # and treat naive timestamps as UTC so comparisons never mix zones.
            ts = ts.replace(tzinfo=timezone.utc)
        if ts < last_ts:
            # The query window starts at whole days, so the values of the day
            # that was imported last are returned again. Skipping them is
            # expected, report once per batch instead of per quarter hour.
            skipped += 1
            continue
        last_ts = ts
        reading = value.get("messwert", value.get("wert"))
        if reading is None:
            # Usually this means that the measurement is not yet in the WSTW database.
            continue
        reading = Decimal(reading * factor)
        if ts.minute % 15 != 0 or ts.second != 0 or ts.microsecond != 0:
            _LOGGER.warning(f"Unexpected time detected in historic data: {value}")
        dates[ts.replace(minute=0)] += reading
        if value.get("qualitaet") not in (None, "VAL"):
            _LOGGER.debug(f"Not seen that before: Unverified value found for {ts}: {reading}")
    if skipped:
        _LOGGER.debug("Ignored %d values before the last collected timestamp %s", skipped, start)
    return dict(dates)


def _bucket(messwerte: dict, start: datetime) -> dict:
    """Bucket the measured values of a normalized messwerte response by hour."""
    factor = unit_factor(messwerte["unitOfMeasurement"])
    return _bucket_by_hour(messwerte.get("messwerte") or [], factor, start)


class Importer:

    def __init__(self, hass: HomeAssistant, async_smartmeter: AsyncSmartmeter, zaehlpunkt: str, unit_of_measurement: str, granularity: ValueType = ValueType.QUARTER_HOUR, fetch_interval_hours: float = DEFAULT_FETCH_INTERVAL):
        self.id = f'{DOMAIN}:{zaehlpunkt.lower()}'
        self.zaehlpunkt = zaehlpunkt
        self.granularity = granularity
        self.unit_of_measurement = unit_of_measurement
        self.hass = hass
        self.async_smartmeter = async_smartmeter
        self.fetch_interval_hours = fetch_interval_hours

    def is_last_inserted_stat_valid(self, last_inserted_stat):
        return len(last_inserted_stat) == 1 and len(last_inserted_stat[self.id]) == 1 and \
            "sum" in last_inserted_stat[self.id][0] and "end" in last_inserted_stat[self.id][0]

    def prepare_start_off_point(self, last_inserted_stat):
        # Previous data found in the statistics table
        _sum = Decimal(last_inserted_stat[self.id][0]["sum"])
        # The next start is the previous end
        # XXX: since HA core 2022.12, we get a datetime and not a str...
        # XXX: since HA core 2023.03, we get a float and not a datetime...
        start = last_inserted_stat[self.id][0]["end"]
        if isinstance(start, (int, float)):
            start = dt_util.utc_from_timestamp(start)
        if isinstance(start, str):
            start = dt_util.parse_datetime(start)

        if not isinstance(start, datetime):
            _LOGGER.error("HA core decided to change the return type AGAIN! "
                          "Please open a bug report. "
                          "Additional Information: %s Type: %s",
                          last_inserted_stat,
                          type(last_inserted_stat[self.id][0]["end"]))
            return None
        if start.tzinfo is None:
            # HA stores timezone-aware datetimes; be defensive and treat naive
            # ones as UTC so the comparison below never mixes zones.
            start = start.replace(tzinfo=timezone.utc)
        _LOGGER.debug("New starting datetime: %s", start)

        # Extra check to not strain the API too much:
        # If the last insert date is younger than the fetch interval, simply exit
        # here, because we will not get any (new) data from the API.
        min_wait = timedelta(hours=self.fetch_interval_hours)
        delta_t = datetime.now(timezone.utc).replace(microsecond=0) - start.replace(microsecond=0)
        if delta_t <= min_wait:
            _LOGGER.debug(
                "Not querying the API, because last update is not older than %s hours. "
                "Earliest update in %s", self.fetch_interval_hours, min_wait - delta_t,
            )
            return None
        return start, _sum

    async def async_import(self):
        # Query the statistics database for the last value
        # It is crucial to use get_instance here!
        last_inserted_stat = await get_instance(
            self.hass
        ).async_add_executor_job(
            get_last_statistics,
            self.hass,
            1,  # Get at most one entry
            self.id,  # of this sensor
            True,  # convert the units
            # XXX: since HA core 2022.12 need to specify this:
            {"sum", "state"},  # the fields we want to query (state might be used in the future)
        )
        _LOGGER.debug("Last inserted stat: %s" % last_inserted_stat)
        try:
            await self.async_smartmeter.login()
            zaehlpunkt = await (self.async_smartmeter.get_zaehlpunkt(self.zaehlpunkt))

            if not self.async_smartmeter.is_active(zaehlpunkt):
                _LOGGER.debug("Smartmeter %s is not active" % zaehlpunkt)
                return

            if not self.is_last_inserted_stat_valid(last_inserted_stat):
                # No previous data - start from scratch
                _LOGGER.warning("Starting import of historical data. This might take some time.")
                _sum = await self._initial_import_statistics()
            else:
                start_off_point = self.prepare_start_off_point(last_inserted_stat)
                if start_off_point is None:
                    return
                start, _sum = start_off_point
                _sum = await self._incremental_import_statistics(start, _sum)

            # XXX: Note that the state of this sensor must never be an integer value, such as 0!
            # If it is set to any number, home assistant will assume that a negative consumption
            # compensated the last statistics entry and add a negative consumption in the energy
            # dashboard.
            # This is a technical debt of HA, as we cannot import statistics and have states at the
            # same time.
            # Due to None, the sensor will always show "unkown" - but that is currently the only way
            # how historical data can be imported without rewriting the database on our own...
            last_inserted_stat = await get_instance(self.hass).async_add_executor_job(
                get_last_statistics,
                self.hass,
                1,  # Get at most one entry
                self.id,  # of this sensor's statistics
                True,  # convert the units
                {"sum"}  # the fields we want to query
            )
            _LOGGER.debug("Last inserted stat: %s", last_inserted_stat)
        except TimeoutError as e:
            _LOGGER.warning("Error retrieving data from smart meter api - Timeout: %s" % e)
        except (RuntimeError, WNAPIError, NotImplementedError) as e:
            _LOGGER.warning("Error retrieving data from smart meter api - Error: %s", e)

    def get_statistics_metadata(self):
        return StatisticMetaData(
            source=DOMAIN,
            statistic_id=self.id,
            name=self.zaehlpunkt,
            unit_of_measurement=self.unit_of_measurement,
            mean_type=StatisticMeanType.NONE,
            unit_class=EnergyConverter.UNIT_CLASS,
            has_sum=True,
        )

    async def _initial_import_statistics(self):
        # Only the initial backfill can span a granularity opt-in, so only it
        # layers quarter-hour data over a daily floor.
        return await self._import_statistics(recover_quarter_hour=True)

    async def _incremental_import_statistics(self, start: datetime, total_usage: Decimal):
        return await self._import_statistics(start=start, total_usage=total_usage)

    async def _fetch(self, start: datetime, end: datetime, granularity: ValueType) -> dict:
        return await self.async_smartmeter.get_messwerte(self.zaehlpunkt, start, end, granularity)

    async def _get_messwerte(self, start: datetime, end: datetime) -> dict:
        """Fetch at the configured granularity, falling back to daily once if empty."""
        data = await self._fetch(start, end, self.granularity)
        # The quarter-hour feed can be empty even though the meter is registered,
        # while the daily values are still available.
        if self.granularity != ValueType.DAY and data["unitOfMeasurement"] is None:
            _LOGGER.info("No %s data for %s; falling back to daily granularity",
                         self.granularity.value, self.zaehlpunkt)
            return await self._fetch(start, end, ValueType.DAY)
        return data

    async def _collect_with_daily_floor(self, start: datetime, end: datetime) -> dict:
        """Fetch daily as a floor and layer quarter-hour on top, unconditionally.

        WienerNetze may report a valid quarter-hour response that silently omits
        everything before the real opt-in date, so we can't tell from the
        quarter-hour fetch alone whether the daily floor is needed - always fetch
        both and let quarter-hour win wherever it actually reports a value.
        """
        daily = await self._fetch(start, end, ValueType.DAY)
        if daily["unitOfMeasurement"] is None:
            _LOGGER.warning("Unit of measurement is None! Aborting import...")
            return {}
        dates = _bucket(daily, start)

        quarter_hour = await self._fetch(start, end, ValueType.QUARTER_HOUR)
        if quarter_hour["unitOfMeasurement"] is None:
            return dates
        return {**dates, **_bucket(quarter_hour, start)}

    async def _collect_dates(self, start: datetime, end: datetime, recover_quarter_hour: bool) -> dict:
        if recover_quarter_hour and self.granularity == ValueType.QUARTER_HOUR:
            return await self._collect_with_daily_floor(start, end)

        messwerte = await self._get_messwerte(start, end)
        _LOGGER.debug(f"Mapped historical data: {messwerte}")
        if messwerte["unitOfMeasurement"] is None:
            _LOGGER.warning("Unit of measurement is None! Aborting import...")
            return {}
        return _bucket(messwerte, start)

    async def _import_statistics(self, start: datetime = None, end: datetime = None, total_usage: Decimal = Decimal(0),
                                 recover_quarter_hour: bool = False) -> Optional[Decimal]:
        """Import statistics"""

        start = start if start is not None else datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=365 * 3)
        end = end if end is not None else datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

        if start.tzinfo is None:
            raise ValueError("start datetime must be timezone-aware!")

        _LOGGER.debug("Selecting data up to %s" % end)
        if start > end:
            _LOGGER.warning(f"Ignoring async update since last import happened in the future (should not happen) {start} > {end}")
            return None

        dates = await self._collect_dates(start, end, recover_quarter_hour)
        if not dates or sum(dates.values()) == 0:
            _LOGGER.debug(f"Batch of data starting at {start} does not contain any values. Seems there is nothing to import, yet.")
            return None

        statistics = []
        metadata = self.get_statistics_metadata()
        for ts, usage in sorted(dates.items(), key=itemgetter(0)):
            total_usage += usage
            statistics.append(StatisticData(start=ts, sum=total_usage, state=float(usage)))
        _LOGGER.debug(f"Importing statistics from {statistics[0]} to {statistics[-1]}")
        async_add_external_statistics(self.hass, metadata, statistics)
        return total_usage
