"""Platform for Crestron Button integration."""

import voluptuous as vol

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import CONF_NAME, CONF_DEVICE_CLASS
import homeassistant.helpers.config_validation as cv
from homeassistant.core import callback
from homeassistant.helpers.event import async_call_later

from . import get_hub
from .const import (
    CONF_HUB,
    CONF_PRESS_JOIN,
    CONF_PULSE_DURATION,
)
from .entity import CrestronEntity, parse_enum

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


class CrestronButton(CrestronEntity, ButtonEntity):
    """Momentary button pulsing a Crestron digital join."""

    def __init__(self, hub, config):
        super().__init__(hub, config, "button")
        self._press_join = config.get(CONF_PRESS_JOIN)
        self._pulse_duration = config.get(CONF_PULSE_DURATION, 0.2)
        self._release_unsub = None
        self._attr_device_class = parse_enum(
            ButtonDeviceClass,
            config.get(CONF_DEVICE_CLASS),
            "button device_class",
            self._name,
        )

    async def async_will_remove_from_hass(self):
        if self._release_unsub is not None:
            self._release_unsub()
            self._release_unsub = None
        await super().async_will_remove_from_hass()

    async def async_press(self):
        if self._release_unsub is not None:
            self._release_unsub()
            self._release_unsub = None
        self._hub.set_digital(self._press_join, True)
        if self._pulse_duration > 0:
            @callback
            def _release(_now):
                self._release_unsub = None
                self._hub.set_digital(self._press_join, False)

            self._release_unsub = async_call_later(self.hass, self._pulse_duration, _release)
        else:
            self._hub.set_digital(self._press_join, False)
