"""
    api constants
"""
import enum

# Only these OBIS codes (the measured values) are consumed by the integration:
VALID_OBIS_CODES = {
    "1-1:1.8.0",  #: Total meter reading of consumption in Wh on selected day(s) - used by Wiener Netze as "Zählerstand"
    "1-1:1.9.0",  #: Measured value of consumption in Wh in quarter hour or daily steps - also used for heat pumps
    "1-1:2.8.0",  #: Total meter reading of production/feeding in Wh on selected day(s)
    "1-1:2.9.0",  #: Measured value of production/feeding in Wh in quarter hour or daily steps
}
# Cumulative counter readings, what the total-reading sensor asks for.
METER_READING_OBIS = ("1-1:1.8.0", "1-1:2.8.0")
# Values measured per interval (quarter hour / day), what the importer consumes.
MEASURED_OBIS = ("1-1:1.9.0", "1-1:2.9.0")
# Deterministic preference if a response carries several valid zaehlwerke.
OBIS_PREFERENCE = METER_READING_OBIS + MEASURED_OBIS


class ValueType(enum.Enum):
    """Possible 'wertetyp' values accepted by the API's messwerte endpoints."""
    METER_READ = "METER_READ"  #: cumulative counter value for the day
    DAY = "DAY"  #: consumption/production of the whole day
    QUARTER_HOUR = "QUARTER_HOUR"  #: consumption/production in 15 minute steps

    @staticmethod
    def from_str(label):
        """Resolve a ValueType from its (user facing) string representation."""
        match str(label).upper().replace("-", "_"):
            case "METER_READ":
                return ValueType.METER_READ
            case "DAY":
                return ValueType.DAY
            case "QUARTER_HOUR":
                return ValueType.QUARTER_HOUR
            case _:
                raise NotImplementedError(f"ValueType {label} not implemented")
