"""Shared base entity and helpers for Crestron platforms."""

import logging

from homeassistant.const import CONF_NAME
from homeassistant.helpers.entity import Entity
from homeassistant.util import slugify

from .const import CONF_HUB, DEFAULT_HUB, DOMAIN

_LOGGER = logging.getLogger(__name__)


def parse_enum(enum_cls, raw_value, label, entity_name, default=None):
    """Parse an optional HA enum value, ignoring empty/'none' and invalid values."""
    if raw_value is None or str(raw_value).strip().lower() in ("", "none"):
        return default
    try:
        return enum_cls(raw_value)
    except ValueError:
        _LOGGER.warning(
            "Invalid %s '%s' for '%s'; using %s",
            label,
            raw_value,
            entity_name,
            default,
        )
        return default


class CrestronEntity(Entity):
    """Base entity handling hub subscription, availability, and unique_id."""

    def __init__(self, hub, config, platform):
        super().__init__()
        self._hub = hub
        self._name = config.get(CONF_NAME)
        hub_name = config.get(CONF_HUB)
        if not hub_name or hub_name == DEFAULT_HUB:
            self._unique_id = slugify(f"{DOMAIN}_{platform}_{self._name}")
        else:
            self._unique_id = slugify(f"{DOMAIN}_{hub_name}_{platform}_{self._name}")

    @property
    def _subscribed_joins(self):
        return {"available"}

    async def async_added_to_hass(self):
        self._hub.register_callback(self.process_callback, joins=self._subscribed_joins)

    async def async_will_remove_from_hass(self):
        self._hub.remove_callback(self.process_callback)

    async def process_callback(self, cbtype, value):
        self.async_write_ha_state()

    @property
    def available(self):
        return self._hub.is_available()

    @property
    def name(self):
        return self._name

    @property
    def should_poll(self):
        return False

    @property
    def unique_id(self):
        return self._unique_id
