"""Platform for Crestron Button integration."""

import logging
import voluptuous as vol

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import CONF_NAME, CONF_DEVICE_CLASS
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.event import call_later
from homeassistant.util import slugify

from . import get_hub
from .const import (
    DOMAIN,
    DEFAULT_HUB,
    CONF_HUB,
    CONF_PRESS_JOIN,
    CONF_PULSE_DURATION,
)

_LOGGER = logging.getLogger(__name__)

PLATFORM_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_HUB): cv.string,
        vol.Required(CONF_NAME): cv.string,
        vol.Required(CONF_PRESS_JOIN): cv.positive_int,
        vol.Optional(CONF_PULSE_DURATION, default=0.2): vol.All(
            vol.Coerce(float), vol.Range(min=0.0, max=10.0)
        ),
        vol.Optional(CONF_DEVICE_CLASS): cv.string,
    },
    extra=vol.ALLOW_EXTRA,
)


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    hub = get_hub(hass, config.get(CONF_HUB))
    if hub is None:
        return
    async_add_entities([CrestronButton(hub, config)])


class CrestronButton(ButtonEntity):
    """Momentary button pulsing a Crestron digital join."""

    def __init__(self, hub, config):
        self._hub = hub
        self._name = config.get(CONF_NAME)
        self._press_join = config.get(CONF_PRESS_JOIN)
        self._pulse_duration = config.get(CONF_PULSE_DURATION, 0.2)
        self._release_unsub = None

        raw_device_class = config.get(CONF_DEVICE_CLASS)
        if raw_device_class is None or raw_device_class.strip().lower() in ("", "none"):
            self._attr_device_class = None
        else:
            try:
                self._attr_device_class = ButtonDeviceClass(raw_device_class)
            except ValueError:
                _LOGGER.warning(
                    "Invalid button device_class '%s' for '%s'; ignoring",
                    raw_device_class,
                    self._name,
                )
                self._attr_device_class = None

        hub_name = config.get(CONF_HUB)
        if not hub_name or hub_name == DEFAULT_HUB:
            self._unique_id = slugify(f"{DOMAIN}_button_{self._name}")
        else:
            self._unique_id = slugify(f"{DOMAIN}_{hub_name}_button_{self._name}")

    async def async_added_to_hass(self):
        self._hub.register_callback(self.process_callback, joins={"available"})

    async def async_will_remove_from_hass(self):
        if self._release_unsub is not None:
            self._release_unsub()
            self._release_unsub = None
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

    async def async_press(self):
        if self._release_unsub is not None:
            self._release_unsub()
            self._release_unsub = None
        self._hub.set_digital(self._press_join, True)
        if self._pulse_duration > 0:
            def _release(_now):
                self._release_unsub = None
                self._hub.set_digital(self._press_join, False)

            self._release_unsub = call_later(self.hass, self._pulse_duration, _release)
        else:
            self._hub.set_digital(self._press_join, False)
