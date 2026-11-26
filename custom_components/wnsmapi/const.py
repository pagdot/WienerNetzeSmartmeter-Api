"""
    component constants
"""
DOMAIN = "wnsmapi"

# Credentials of the Wiener Stadtwerke developer portal / Smart Meter portal.
CONF_CLIENT_ID = "client_id"
CONF_CLIENT_SECRET = "client_secret"
CONF_API_KEY = "api_key"

CONF_ZAEHLPUNKTE = "zaehlpunkte"

# Optional tuning of the API client (see the wiener-netze-smart-meter-api wrapper).
CONF_MAX_RETRIES = "max_retries"
CONF_RETRY_DELAY = "retry_delay"
CONF_TIMEOUT = "timeout"
# Split long queries into chunks of that many days when paginating.
CONF_CHUNK_DAYS = "chunk_days"

# Options accepted by the API client constructor (chunk_days is per query).
CONF_CLIENT_CONSTRUCTOR_KEYS = (
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_API_KEY,
    CONF_MAX_RETRIES,
    CONF_RETRY_DELAY,
    CONF_TIMEOUT,
)

# All tunable options the integration understands.
CONF_CLIENT_OPTIONS = (
    CONF_MAX_RETRIES,
    CONF_RETRY_DELAY,
    CONF_TIMEOUT,
    CONF_CHUNK_DAYS,
)

# How often, in hours, to fetch new data for the sensor and the energy dashboard.
CONF_FETCH_INTERVAL = "fetch_interval"
DEFAULT_FETCH_INTERVAL = 3

DEFAULT_OPTIONS = {
    CONF_MAX_RETRIES: 3,
    CONF_RETRY_DELAY: 5,
    CONF_TIMEOUT: 10,
    CONF_CHUNK_DAYS: 30,
}
