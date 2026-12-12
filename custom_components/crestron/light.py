"""Platform for Crestron Light integration."""
import voluptuous as vol
import logging

import homeassistant.helpers.config_validation as cv
from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity
from homeassistant.util import slugify
from homeassistant.const import CONF_NAME
from . import get_hub
from .const import (
    DOMAIN,
    DEFAULT_HUB,
    CONF_HUB,
    CONF_BRIGHTNESS_JOIN,
    CONF_BRIGHTNESS_DEFAULT,
    CONF_BRIGHTNESS_SUPPORTED,
)

_LOGGER = logging.getLogger(__name__)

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
    entity = [CrestronLight(hub, config)]
    async_add_entities(entity)


class CrestronLight(LightEntity):
    def __init__(self, hub, config):
        self._hub = hub
        self._name = config.get(CONF_NAME)
        self._brightness_join = config.get(CONF_BRIGHTNESS_JOIN)
        self._brightness_default = config.get(CONF_BRIGHTNESS_DEFAULT)
        self._brightness_supported = config.get(CONF_BRIGHTNESS_SUPPORTED)
        if self._brightness_supported:
            self._attr_color_mode = ColorMode.BRIGHTNESS
            self._attr_supported_color_modes = {ColorMode.BRIGHTNESS}
        else:
            self._attr_color_mode = ColorMode.ONOFF
            self._attr_supported_color_modes = {ColorMode.ONOFF}
        hub_name = config.get(CONF_HUB)
        if not hub_name or hub_name == DEFAULT_HUB:
            self._unique_id = slugify(f"{DOMAIN}_light_{self._name}")
        else:
            self._unique_id = slugify(f"{DOMAIN}_{hub_name}_light_{self._name}")

    async def async_added_to_hass(self):
        self._hub.register_callback(
            self.process_callback, joins={f"a{self._brightness_join}", "available"}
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
    def should_poll(self):
        return False

    @property
    def brightness(self):
        return int(self._hub.get_analog(self._brightness_join) / 257)

    @property
    def is_on(self):
        return bool(self.brightness)

    @property
    def unique_id(self):
        return self._unique_id

    async def async_turn_on(self, **kwargs):
        if ATTR_BRIGHTNESS in kwargs:
            self._hub.set_analog(self._brightness_join, int(kwargs[ATTR_BRIGHTNESS] * 257))
        else:
            self._hub.set_analog(self._brightness_join, self._brightness_default * 257)

    async def async_turn_off(self, **kwargs):
        self._hub.set_analog(self._brightness_join, 0)
