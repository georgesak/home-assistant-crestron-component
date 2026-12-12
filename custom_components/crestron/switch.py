"""Platform for Crestron Switch integration."""

import voluptuous as vol

import homeassistant.helpers.config_validation as cv
from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_ON, STATE_OFF, CONF_NAME, CONF_DEVICE_CLASS
from . import get_hub
from .const import CONF_HUB, CONF_SWITCH_JOIN
from .entity import CrestronEntity

PLATFORM_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_HUB): cv.string,
        vol.Required(CONF_NAME): cv.string,
        vol.Optional(CONF_DEVICE_CLASS): cv.string,
        vol.Required(CONF_SWITCH_JOIN): cv.positive_int,
    },
    extra=vol.ALLOW_EXTRA,
)


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    hub = get_hub(hass, config.get(CONF_HUB))
    if hub is None:
        return
    async_add_entities([CrestronSwitch(hub, config)])


class CrestronSwitch(CrestronEntity, SwitchEntity):
    def __init__(self, hub, config):
        super().__init__(hub, config, "switch")
        self._switch_join = config.get(CONF_SWITCH_JOIN)
        self._device_class = config.get(CONF_DEVICE_CLASS, "switch")

    @property
    def _subscribed_joins(self):
        return {f"d{self._switch_join}", "available"}

    @property
    def device_class(self):
        return self._device_class

    @property
    def state(self):
        if self._hub.get_digital(self._switch_join):
            return STATE_ON
        else:
            return STATE_OFF

    @property
    def is_on(self):
        return self._hub.get_digital(self._switch_join)

    async def async_turn_on(self, **kwargs):
        self._hub.set_digital(self._switch_join, True)

    async def async_turn_off(self, **kwargs):
        self._hub.set_digital(self._switch_join, False)
