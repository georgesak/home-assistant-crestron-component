"""Platform for Crestron Shades integration."""

import logging
import voluptuous as vol
import homeassistant.helpers.config_validation as cv

from homeassistant.util import slugify
from homeassistant.helpers.event import call_later
from homeassistant.components.cover import (
    CoverDeviceClass,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.const import CONF_NAME, CONF_TYPE
from . import get_hub
from .const import (
    DOMAIN,
    DEFAULT_HUB,
    CONF_HUB,
    CONF_IS_OPENING_JOIN,
    CONF_IS_CLOSING_JOIN,
    CONF_IS_CLOSED_JOIN,
    CONF_STOP_JOIN,
    CONF_POS_JOIN,
)

_LOGGER = logging.getLogger(__name__)

PLATFORM_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_HUB): cv.string,
        vol.Required(CONF_NAME): cv.string,
        vol.Optional(CONF_TYPE, default="shade"): cv.string,
        vol.Required(CONF_POS_JOIN): cv.positive_int,           
        vol.Required(CONF_IS_OPENING_JOIN): cv.positive_int,
        vol.Required(CONF_IS_CLOSING_JOIN): cv.positive_int,
        vol.Required(CONF_IS_CLOSED_JOIN): cv.positive_int,
        vol.Required(CONF_STOP_JOIN): cv.positive_int,
    },
    extra=vol.ALLOW_EXTRA,
)

async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    hub = get_hub(hass, config.get(CONF_HUB))
    if hub is None:
        return
    entity = [CrestronShade(hub, config)]
    async_add_entities(entity)

class CrestronShade(CoverEntity):
    def __init__(self, hub, config):
        self._hub = hub
        self._name = config.get(CONF_NAME)
        raw_type = config.get(CONF_TYPE, "shade")
        try:
            self._device_class = CoverDeviceClass(raw_type)
        except ValueError:
            _LOGGER.warning(
                "Invalid cover type '%s' for '%s'; defaulting to shade",
                raw_type,
                self._name,
            )
            self._device_class = CoverDeviceClass.SHADE
        self._supported_features = (
            CoverEntityFeature.OPEN
            | CoverEntityFeature.CLOSE
            | CoverEntityFeature.SET_POSITION
            | CoverEntityFeature.STOP
        )
        self._should_poll = False
        self._is_opening_join = config.get(CONF_IS_OPENING_JOIN)
        self._is_closing_join = config.get(CONF_IS_CLOSING_JOIN)
        self._is_closed_join = config.get(CONF_IS_CLOSED_JOIN)
        self._stop_join = config.get(CONF_STOP_JOIN)
        self._pos_join = config.get(CONF_POS_JOIN)
        hub_name = config.get(CONF_HUB)
        if not hub_name or hub_name == DEFAULT_HUB:
            self._unique_id = slugify(f"{DOMAIN}_cover_{self._name}")
        else:
            self._unique_id = slugify(f"{DOMAIN}_{hub_name}_cover_{self._name}")

    async def async_added_to_hass(self):
        self._hub.register_callback(
            self.process_callback,
            joins={
                f"a{self._pos_join}",
                f"d{self._is_opening_join}",
                f"d{self._is_closing_join}",
                f"d{self._is_closed_join}",
                "available",
            },
        )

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
    def device_class(self):
        return self._device_class

    @property
    def supported_features(self):
        return self._supported_features

    @property
    def should_poll(self):
        return self._should_poll

    @property
    def current_cover_position(self):
        return self._hub.get_analog(self._pos_join) / 655.35

    @property
    def is_opening(self):
        return self._hub.get_digital(self._is_opening_join)

    @property
    def is_closing(self):
        return self._hub.get_digital(self._is_closing_join)

    @property
    def is_closed(self):
        return self._hub.get_digital(self._is_closed_join)

    @property
    def unique_id(self):
        return self._unique_id

    async def async_set_cover_position(self, **kwargs):
        pos = max(0, min(65535, round(kwargs["position"] * 655.35)))
        self._hub.set_analog(self._pos_join, pos)

    async def async_open_cover(self, **kwargs):
        self._hub.set_analog(self._pos_join, 0xFFFF)

    async def async_close_cover(self, **kwargs):
        self._hub.set_analog(self._pos_join, 0)

    async def async_stop_cover(self, **kwargs):
        self._hub.set_digital(self._stop_join, 1)
        call_later(self.hass, 0.2, lambda _: self._hub.set_digital(self._stop_join, 0))
