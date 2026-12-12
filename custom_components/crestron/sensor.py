"""Platform for Crestron Sensor integration."""

import voluptuous as vol
import logging

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import CONF_NAME, CONF_DEVICE_CLASS, CONF_UNIT_OF_MEASUREMENT
import homeassistant.helpers.config_validation as cv
from homeassistant.util import slugify

from . import get_hub
from .const import (
    DOMAIN,
    DEFAULT_HUB,
    CONF_HUB,
    CONF_VALUE_JOIN,
    CONF_SERIAL_JOIN,
    CONF_DIVISOR,
    CONF_STATE_CLASS,
)

_LOGGER = logging.getLogger(__name__)


def _validate_sensor_joins(config):
    """Ensure exactly one of value_join or serial_join is configured."""
    has_analog = CONF_VALUE_JOIN in config
    has_serial = CONF_SERIAL_JOIN in config
    if has_analog == has_serial:
        raise vol.Invalid(
            "Crestron sensor must specify exactly one of 'value_join' or 'serial_join'"
        )
    return config


PLATFORM_SCHEMA = vol.All(
    vol.Schema(
        {
            vol.Optional(CONF_HUB): cv.string,
            vol.Required(CONF_NAME): cv.string,
            vol.Optional(CONF_VALUE_JOIN): cv.positive_int,
            vol.Optional(CONF_SERIAL_JOIN): cv.positive_int,
            vol.Optional(CONF_DEVICE_CLASS): cv.string,
            vol.Optional(CONF_UNIT_OF_MEASUREMENT): cv.string,
            vol.Optional(CONF_DIVISOR, default=1): int,
            vol.Optional(CONF_STATE_CLASS): cv.string,
        },
        extra=vol.ALLOW_EXTRA,
    ),
    _validate_sensor_joins,
)


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    hub = get_hub(hass, config.get(CONF_HUB))
    if hub is None:
        return
    entity = [CrestronSensor(hub, config)]
    async_add_entities(entity)


class CrestronSensor(SensorEntity):
    def __init__(self, hub, config):
        self._hub = hub
        self._name = config.get(CONF_NAME)
        self._join = config.get(CONF_VALUE_JOIN)
        self._serial_join = config.get(CONF_SERIAL_JOIN)
        self._divisor = config.get(CONF_DIVISOR, 1)
        self._attr_native_unit_of_measurement = config.get(CONF_UNIT_OF_MEASUREMENT)

        raw_device_class = config.get(CONF_DEVICE_CLASS)
        if raw_device_class is None or raw_device_class.strip().lower() in ("", "none"):
            self._attr_device_class = None
        else:
            try:
                self._attr_device_class = SensorDeviceClass(raw_device_class)
            except ValueError:
                _LOGGER.warning(
                    "Invalid sensor device_class '%s' for '%s'; ignoring",
                    raw_device_class,
                    self._name,
                )
                self._attr_device_class = None

        raw_state_class = config.get(CONF_STATE_CLASS)
        if raw_state_class is None or raw_state_class.strip().lower() in ("", "none"):
            self._attr_state_class = None
        else:
            try:
                self._attr_state_class = SensorStateClass(raw_state_class)
            except ValueError:
                _LOGGER.warning(
                    "Invalid sensor state_class '%s' for '%s'; ignoring",
                    raw_state_class,
                    self._name,
                )
                self._attr_state_class = None

        hub_name = config.get(CONF_HUB)
        if not hub_name or hub_name == DEFAULT_HUB:
            self._unique_id = slugify(f"{DOMAIN}_sensor_{self._name}")
        else:
            self._unique_id = slugify(f"{DOMAIN}_{hub_name}_sensor_{self._name}")

    async def async_added_to_hass(self):
        join_key = (
            f"s{self._serial_join}"
            if self._serial_join is not None
            else f"a{self._join}"
        )
        self._hub.register_callback(
            self.process_callback, joins={join_key, "available"}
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
    def native_value(self):
        if self._serial_join is not None:
            return self._hub.get_serial(self._serial_join)
        return self._hub.get_analog(self._join) / self._divisor

    @property
    def unique_id(self):
        return self._unique_id
