"""Platform for Crestron Light integration."""

import voluptuous as vol

import homeassistant.helpers.config_validation as cv
from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity
from homeassistant.const import CONF_NAME

from . import get_hub
from .const import (
    CONF_HUB,
    CONF_BRIGHTNESS_JOIN,
    CONF_BRIGHTNESS_DEFAULT,
    CONF_BRIGHTNESS_SUPPORTED,
)
from .entity import CrestronEntity

PLATFORM_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_HUB): cv.string,
        vol.Required(CONF_NAME): cv.string,
        vol.Required(CONF_BRIGHTNESS_JOIN): cv.positive_int,
        vol.Optional(CONF_BRIGHTNESS_DEFAULT, default=255): cv.positive_int,
        vol.Optional(CONF_BRIGHTNESS_SUPPORTED, default=True): cv.boolean,
    },
    extra=vol.ALLOW_EXTRA,
)


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    hub = get_hub(hass, config.get(CONF_HUB))
    if hub is None:
        return
    async_add_entities([CrestronLight(hub, config)])


class CrestronLight(CrestronEntity, LightEntity):
    def __init__(self, hub, config):
        super().__init__(hub, config, "light")
        self._brightness_join = config.get(CONF_BRIGHTNESS_JOIN)
        self._brightness_default = config.get(CONF_BRIGHTNESS_DEFAULT)
        self._brightness_supported = config.get(CONF_BRIGHTNESS_SUPPORTED)
        if self._brightness_supported:
            self._attr_color_mode = ColorMode.BRIGHTNESS
            self._attr_supported_color_modes = {ColorMode.BRIGHTNESS}
        else:
            self._attr_color_mode = ColorMode.ONOFF
            self._attr_supported_color_modes = {ColorMode.ONOFF}

    @property
    def _subscribed_joins(self):
        return {f"a{self._brightness_join}", "available"}

    @property
    def brightness(self):
        return int(self._hub.get_analog(self._brightness_join) / 257)

    @property
    def is_on(self):
        return bool(self.brightness)

    async def async_turn_on(self, **kwargs):
        if ATTR_BRIGHTNESS in kwargs:
            self._hub.set_analog(self._brightness_join, int(kwargs[ATTR_BRIGHTNESS] * 257))
        else:
            self._hub.set_analog(self._brightness_join, self._brightness_default * 257)

    async def async_turn_off(self, **kwargs):
        self._hub.set_analog(self._brightness_join, 0)
