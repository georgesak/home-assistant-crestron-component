"""Platform for Crestron Thermostat integration."""

import voluptuous as vol
import logging

import homeassistant.helpers.config_validation as cv
from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature
from homeassistant.components.climate.const import (
    HVACMode,
    HVACAction,
    FAN_ON,
    FAN_AUTO,
)
from homeassistant.util import slugify
from homeassistant.const import CONF_NAME

from . import get_hub
from .const import (
    DOMAIN,
    DEFAULT_HUB,
    CONF_HUB,
    CONF_HEAT_SP_JOIN,
    CONF_COOL_SP_JOIN,
    CONF_REG_TEMP_JOIN,
    CONF_MODE_HEAT_JOIN,
    CONF_MODE_COOL_JOIN,
    CONF_MODE_AUTO_JOIN,
    CONF_MODE_OFF_JOIN,
    CONF_FAN_ON_JOIN,
    CONF_FAN_AUTO_JOIN,
    CONF_H1_JOIN,
    CONF_H2_JOIN,
    CONF_C1_JOIN,
    CONF_C2_JOIN,
    CONF_FA_JOIN,
)

_LOGGER = logging.getLogger(__name__)

PLATFORM_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_HUB): cv.string,
        vol.Required(CONF_NAME): cv.string,
        vol.Required(CONF_HEAT_SP_JOIN): cv.positive_int,
        vol.Required(CONF_COOL_SP_JOIN): cv.positive_int,
        vol.Required(CONF_REG_TEMP_JOIN): cv.positive_int,
        vol.Required(CONF_MODE_HEAT_JOIN): cv.positive_int,
        vol.Required(CONF_MODE_COOL_JOIN): cv.positive_int,
        vol.Required(CONF_MODE_AUTO_JOIN): cv.positive_int,
        vol.Required(CONF_MODE_OFF_JOIN): cv.positive_int,
        vol.Required(CONF_FAN_ON_JOIN): cv.positive_int,
        vol.Required(CONF_FAN_AUTO_JOIN): cv.positive_int,
        vol.Required(CONF_H1_JOIN): cv.positive_int,
        vol.Optional(CONF_H2_JOIN): cv.positive_int,
        vol.Required(CONF_C1_JOIN): cv.positive_int,
        vol.Optional(CONF_C2_JOIN): cv.positive_int,
        vol.Required(CONF_FA_JOIN): cv.positive_int,
    },
    extra=vol.ALLOW_EXTRA,
)

async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    hub = get_hub(hass, config.get(CONF_HUB))
    if hub is None:
        return
    entity = [CrestronThermostat(hub, config, hass.config.units.temperature_unit)]
    async_add_entities(entity)


class CrestronThermostat(ClimateEntity):
    def __init__(self, hub, config, unit):
        self._hub = hub
        self._hvac_modes = [
            HVACMode.HEAT_COOL,
            HVACMode.HEAT,
            HVACMode.COOL,
            HVACMode.OFF,
        ]
        self._fan_modes = [FAN_ON, FAN_AUTO]
        self._attr_supported_features = (
            ClimateEntityFeature.FAN_MODE | ClimateEntityFeature.TARGET_TEMPERATURE_RANGE
        )
        self._should_poll = False
        self._attr_temperature_unit = unit

        self._name = config[CONF_NAME]
        self._heat_sp_join = config[CONF_HEAT_SP_JOIN]
        self._cool_sp_join = config[CONF_COOL_SP_JOIN]
        self._reg_temp_join = config[CONF_REG_TEMP_JOIN]
        self._mode_heat_join = config[CONF_MODE_HEAT_JOIN]
        self._mode_cool_join = config[CONF_MODE_COOL_JOIN]
        self._mode_auto_join = config[CONF_MODE_AUTO_JOIN]
        self._mode_off_join = config[CONF_MODE_OFF_JOIN]
        self._fan_on_join = config[CONF_FAN_ON_JOIN]
        self._fan_auto_join = config[CONF_FAN_AUTO_JOIN]
        self._h1_join = config[CONF_H1_JOIN]
        self._h2_join = config.get(CONF_H2_JOIN)
        self._c1_join = config[CONF_C1_JOIN]
        self._c2_join = config.get(CONF_C2_JOIN)
        self._fa_join = config[CONF_FA_JOIN]
        hub_name = config.get(CONF_HUB)
        if not hub_name or hub_name == DEFAULT_HUB:
            self._unique_id = slugify(f"{DOMAIN}_climate_{self._name}")
        else:
            self._unique_id = slugify(f"{DOMAIN}_{hub_name}_climate_{self._name}")

    async def async_added_to_hass(self):
        joins = {
            f"a{self._reg_temp_join}",
            f"a{self._cool_sp_join}",
            f"a{self._heat_sp_join}",
            f"d{self._mode_auto_join}",
            f"d{self._mode_heat_join}",
            f"d{self._mode_cool_join}",
            f"d{self._mode_off_join}",
            f"d{self._fan_auto_join}",
            f"d{self._fan_on_join}",
            f"d{self._h1_join}",
            f"d{self._c1_join}",
            "available",
        }
        if self._h2_join is not None:
            joins.add(f"d{self._h2_join}")
        if self._c2_join is not None:
            joins.add(f"d{self._c2_join}")
        self._hub.register_callback(self.process_callback, joins=joins)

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
    def hvac_modes(self):
        return self._hvac_modes

    @property
    def fan_modes(self):
        return self._fan_modes

    @property
    def supported_features(self):
        return self._attr_supported_features

    @property
    def should_poll(self):
        return self._should_poll

    @property
    def current_temperature(self):
        return self._hub.get_analog(self._reg_temp_join) / 10

    @property
    def target_temperature_high(self):
        return self._hub.get_analog(self._cool_sp_join) / 10

    @property
    def target_temperature_low(self):
        return self._hub.get_analog(self._heat_sp_join) / 10

    @property
    def hvac_mode(self):
        if self._hub.get_digital(self._mode_auto_join):
            return HVACMode.HEAT_COOL
        if self._hub.get_digital(self._mode_heat_join):
            return HVACMode.HEAT
        if self._hub.get_digital(self._mode_cool_join):
            return HVACMode.COOL
        if self._hub.get_digital(self._mode_off_join):
            return HVACMode.OFF

    @property
    def fan_mode(self):
        if self._hub.get_digital(self._fan_auto_join):
            return FAN_AUTO
        if self._hub.get_digital(self._fan_on_join):
            return FAN_ON

    @property
    def hvac_action(self):
        if self._hub.get_digital(self._h1_join) or self._hub.get_digital(self._h2_join):
            return HVACAction.HEATING
        elif self._hub.get_digital(self._c1_join) or self._hub.get_digital(self._c2_join):
            return HVACAction.COOLING
        else:
            return HVACAction.IDLE

    @property
    def unique_id(self):
        return self._unique_id

    async def async_set_hvac_mode(self, hvac_mode):
        if hvac_mode == HVACMode.HEAT_COOL:
            self._hub.set_digital(self._mode_cool_join, False)
            self._hub.set_digital(self._mode_off_join, False)
            self._hub.set_digital(self._mode_heat_join, False)
            self._hub.set_digital(self._mode_auto_join, True)
        if hvac_mode == HVACMode.HEAT:
            self._hub.set_digital(self._mode_auto_join, False)
            self._hub.set_digital(self._mode_cool_join, False)
            self._hub.set_digital(self._mode_off_join, False)
            self._hub.set_digital(self._mode_heat_join, True)
        if hvac_mode == HVACMode.COOL:
            self._hub.set_digital(self._mode_auto_join, False)
            self._hub.set_digital(self._mode_off_join, False)
            self._hub.set_digital(self._mode_heat_join, False)
            self._hub.set_digital(self._mode_cool_join, True)
        if hvac_mode == HVACMode.OFF:
            self._hub.set_digital(self._mode_auto_join, False)
            self._hub.set_digital(self._mode_cool_join, False)
            self._hub.set_digital(self._mode_heat_join, False)
            self._hub.set_digital(self._mode_off_join, True)

    async def async_set_fan_mode(self, fan_mode):
        if fan_mode == FAN_AUTO:
            self._hub.set_digital(self._fan_on_join, False)
            self._hub.set_digital(self._fan_auto_join, True)
        if fan_mode == FAN_ON:
            self._hub.set_digital(self._fan_auto_join, False)
            self._hub.set_digital(self._fan_on_join, True)

    async def async_set_temperature(self, **kwargs):
        target_temp_low = kwargs.get("target_temp_low")
        target_temp_high = kwargs.get("target_temp_high")
        if target_temp_low is not None:
            self._hub.set_analog(self._heat_sp_join, int(target_temp_low) * 10)
        if target_temp_high is not None:
            self._hub.set_analog(self._cool_sp_join, int(target_temp_high) * 10)
