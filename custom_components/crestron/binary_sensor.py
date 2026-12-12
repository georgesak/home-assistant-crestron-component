"""Platform for Crestron Binary Sensor integration."""

import voluptuous as vol

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import CONF_NAME, CONF_DEVICE_CLASS, EntityCategory
import homeassistant.helpers.config_validation as cv
from homeassistant.util import slugify

from . import get_hub
from .const import DOMAIN, CONF_HUB, CONF_IS_ON_JOIN
from .entity import CrestronEntity, parse_enum

PLATFORM_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_HUB): cv.string,
        vol.Required(CONF_NAME): cv.string,
        vol.Required(CONF_IS_ON_JOIN): cv.positive_int,
        vol.Optional(CONF_DEVICE_CLASS): cv.string,
    },
    extra=vol.ALLOW_EXTRA,
)


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    if discovery_info is not None and discovery_info.get("hub_status"):
        hub_name = discovery_info.get(CONF_HUB)
        hub = get_hub(hass, hub_name)
        if hub is None:
            return
        async_add_entities([CrestronHubStatusBinarySensor(hub, hub_name)])
        return

    hub = get_hub(hass, config.get(CONF_HUB))
    if hub is None:
        return
    async_add_entities([CrestronBinarySensor(hub, config)])


class CrestronHubStatusBinarySensor(BinarySensorEntity):
    """Diagnostic connectivity binary sensor for a Crestron XSIG hub."""

    def __init__(self, hub, hub_name):
        self._hub = hub
        self._hub_name = hub_name
        self._attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
        self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_should_poll = False
        self._attr_name = f"Crestron Hub {hub_name}"
        self._attr_unique_id = slugify(f"{DOMAIN}_{hub_name}_hub_connectivity")

    async def async_added_to_hass(self):
        self._hub.register_callback(self.process_callback, joins={"available"})

    async def async_will_remove_from_hass(self):
        self._hub.remove_callback(self.process_callback)

    async def process_callback(self, cbtype, value):
        self.async_write_ha_state()

    @property
    def available(self):
        return True

    @property
    def is_on(self):
        return self._hub.is_available()

    @property
    def extra_state_attributes(self):
        return {
            "hub": self._hub_name,
            "port": self._hub.port,
            "peer": self._hub.peer,
        }


class CrestronBinarySensor(CrestronEntity, BinarySensorEntity):
    def __init__(self, hub, config):
        super().__init__(hub, config, "binary_sensor")
        self._join = config.get(CONF_IS_ON_JOIN)
        self._attr_device_class = parse_enum(
            BinarySensorDeviceClass,
            config.get(CONF_DEVICE_CLASS),
            "binary_sensor device_class",
            self._name,
        )

    @property
    def _subscribed_joins(self):
        return {f"d{self._join}", "available"}

    @property
    def is_on(self):
        return self._hub.get_digital(self._join)
