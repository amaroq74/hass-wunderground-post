"""Constants for the Weather Underground Post integration."""

DOMAIN = "wunderground_post"
VERSION = "0.1.1"

CONF_STATION_ID = "station_id"
CONF_STATION_KEY = "station_key"
CONF_INTERVAL = "interval"  # seconds
CONF_MIN_GAP = "min_gap"  # seconds
CONF_TRIGGER = "trigger_sensor"

# field -> WU query parameter; the sensor option key is f"sensor_{field}".
FIELDS: dict[str, str] = {
    "wind_direction": "winddir",
    "wind_speed": "windspeedmph",
    "wind_gust": "windgustmph",
    "temperature": "tempf",
    "rain_hour": "rainin",
    "rain_day": "dailyrainin",
    "humidity": "humidity",
    "pressure": "baromin",
    "dew_point": "dewptf",
}

DEFAULT_INTERVAL = 60
MIN_INTERVAL = 30
MAX_INTERVAL = 3600
DEFAULT_MIN_GAP = 5
MIN_MIN_GAP = 3
MAX_MIN_GAP = 60
UPLOAD_TIMEOUT = 15
# Seconds to wait after a trigger change, so the other values that arrive with
# it (e.g. the rest of the same radio packet) are read too.
SETTLE_DELAY = 1.0
