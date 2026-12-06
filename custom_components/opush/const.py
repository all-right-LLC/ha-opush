"""Constants for the Opush integration."""

from typing import Final

DOMAIN: Final = "opush"

DEFAULT_SERVER: Final = "https://opu.sh"
DEFAULT_NAME: Final = "Opush"

CONF_KEY: Final = "key"
CONF_SERVER: Final = "server"
CONF_CHANNEL: Final = "channel"

KEY_PATTERN: Final = r"^[0-9A-Za-z]{22}$"
HEALTH_TIMEOUT: Final = 10.0
