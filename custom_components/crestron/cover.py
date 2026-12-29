"""Platform for Crestron Shades integration."""

import voluptuous as vol
import homeassistant.helpers.config_validation as cv

from homeassistant.core import callback
from homeassistant.helpers.event import async_call_later
from homeassistant.components.cover import (
    CoverDeviceClass,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.const import CONF_NAME, CONF_TYPE
from . import get_hub
from .const import (
    CONF_HUB,
    CONF_IS_OPENING_JOIN,
    CONF_IS_CLOSING_JOIN,
    CONF_IS_CLOSED_JOIN,
    CONF_STOP_JOIN,
    CONF_POS_JOIN,
)
from .entity import CrestronEntity, parse_enum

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
    async_add_entities([CrestronShade(hub, config)])


class CrestronShade(CrestronEntity, CoverEntity):
    def __init__(self, hub, config):
        super().__init__(hub, config, "cover")
        self._device_class = parse_enum(
            CoverDeviceClass,
            config.get(CONF_TYPE, "shade"),
            "cover type",
            self._name,
            default=CoverDeviceClass.SHADE,
        )
        self._supported_features = (
            CoverEntityFeature.OPEN
            | CoverEntityFeature.CLOSE
            | CoverEntityFeature.SET_POSITION
            | CoverEntityFeature.STOP
        )

        self._is_opening_join = config.get(CONF_IS_OPENING_JOIN)
        self._is_closing_join = config.get(CONF_IS_CLOSING_JOIN)
        self._is_closed_join = config.get(CONF_IS_CLOSED_JOIN)
        self._stop_join = config.get(CONF_STOP_JOIN)
        self._pos_join = config.get(CONF_POS_JOIN)

    @property
    def _subscribed_joins(self):
        return {
            f"a{self._pos_join}",
            f"d{self._is_opening_join}",
            f"d{self._is_closing_join}",
            f"d{self._is_closed_join}",
            "available",
        }

    @property
    def device_class(self):
        return self._device_class

    @property
    def supported_features(self):
        return self._supported_features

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

    async def async_set_cover_position(self, **kwargs):
        pos = max(0, min(65535, round(kwargs["position"] * 655.35)))
        self._hub.set_analog(self._pos_join, pos)

    async def async_open_cover(self, **kwargs):
        self._hub.set_analog(self._pos_join, 0xFFFF)

    async def async_close_cover(self, **kwargs):
        self._hub.set_analog(self._pos_join, 0)

    async def async_stop_cover(self, **kwargs):
        self._hub.set_digital(self._stop_join, 1)

        @callback
        def _release(_now):
            self._hub.set_digital(self._stop_join, 0)

        async_call_later(self.hass, 0.2, _release)
