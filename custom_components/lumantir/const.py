"""Constants for the Lumantir integration. No Home Assistant import here (the tests load it on its own)."""
DOMAIN = "lumantir"
NAME = "Lumantir"
BRAND = "L U M A N T I R"

CONF_API_KEY = "api_key"
CONF_COUNTRY = "country"
CONF_REGION = "region"
CONF_SCAN_MINUTES = "scan_interval_minutes"

DEFAULT_SCAN_MINUTES = 45
MIN_SCAN_MINUTES = 15
MAX_SCAN_MINUTES = 1440
WORLD_EVERY_MINUTES = 180  # the world risk moves slowly; refreshing it less often saves daily requests

EVENT_NAME = "lumantir_event"
EVENTS_HOURS = 24
EVENTS_LIMIT = 20  # the most the server returns in one answer
LATEST_IN_ATTRIBUTES = 5
KEEP_SEEN_HOURS = 72

DEFAULT_URL = "https://lumantir.com/mcp"
KEY_URL = "https://lumantir.com/en/agente/"
SITE_URL = "https://lumantir.com"
VERSION = "0.1.0"
