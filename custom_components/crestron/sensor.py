"""Platform for Crestron Sensor integration."""

import voluptuous as vol

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import CONF_NAME, CONF_DEVICE_CLASS, CONF_UNIT_OF_MEASUREMENT
import homeassistant.helpers.config_validation as cv

from . import get_hub
from .const import (
    CONF_HUB,
    CONF_VALUE_JOIN,
    CONF_SERIAL_JOIN,
    CONF_DIVISOR,
    CONF_STATE_CLASS,
)
from .entity import CrestronEntity, parse_enum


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
    async_add_entities([CrestronSensor(hub, config)])


class CrestronSensor(CrestronEntity, SensorEntity):
    def __init__(self, hub, config):
        super().__init__(hub, config, "sensor")
        self._join = config.get(CONF_VALUE_JOIN)
        self._serial_join = config.get(CONF_SERIAL_JOIN)
        self._divisor = config.get(CONF_DIVISOR, 1)
        self._attr_native_unit_of_measurement = config.get(CONF_UNIT_OF_MEASUREMENT)
        self._attr_device_class = parse_enum(
            SensorDeviceClass,
            config.get(CONF_DEVICE_CLASS),
            "sensor device_class",
            self._name,
        )
        self._attr_state_class = parse_enum(
            SensorStateClass,
            config.get(CONF_STATE_CLASS),
            "sensor state_class",
            self._name,
        )

    @property
    def _subscribed_joins(self):
        join_key = (
            f"s{self._serial_join}"
            if self._serial_join is not None
            else f"a{self._join}"
        )
        return {join_key, "available"}

    @property
    def native_value(self):
        if self._serial_join is not None:
            return self._hub.get_serial(self._serial_join)
        return self._hub.get_analog(self._join) / self._divisor
