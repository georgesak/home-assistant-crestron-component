"""Lightweight Home Assistant and voluptuous stubs for unit testing."""

from enum import StrEnum
import os
import re
import sys
import types


def install_ha_stubs():
    """Register minimal Home Assistant stubs in sys.modules if not installed."""
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)

    if "voluptuous" not in sys.modules:
        try:
            import voluptuous  # noqa: F401
        except ImportError:
            vol = types.ModuleType("voluptuous")

            class Invalid(Exception):
                pass

            class _Marker:
                def __init__(self, key, default=None):
                    self.schema = key
                    self.default = default

                def __hash__(self):
                    return hash(self.schema)

                def __eq__(self, other):
                    if isinstance(other, _Marker):
                        return self.schema == other.schema
                    return self.schema == other

            class _Schema:
                def __init__(self, schema, extra=None):
                    self.schema = schema
                    self.extra = extra

                def __call__(self, data):
                    return data

            def _all(*validators):
                def _run(value):
                    res = value
                    for fn in validators:
                        res = fn(res)
                    return res

                return _run

            vol.Invalid = Invalid
            vol.ALLOW_EXTRA = object()
            vol.Schema = _Schema
            vol.All = _all
            vol.Required = lambda key, default=None: _Marker(key, default)
            vol.Optional = lambda key, default=None: _Marker(key, default)
            vol.Coerce = lambda t: t
            vol.Range = lambda min=None, max=None: (lambda v: v)
            sys.modules["voluptuous"] = vol

    if "homeassistant" in sys.modules:
        return

    class _BaseEntity:
        def __init__(self):
            self.hass = None
            self.state_writes = 0

        def async_write_ha_state(self):
            self.state_writes += 1

    class _EntityCategory(StrEnum):
        CONFIG = "config"
        DIAGNOSTIC = "diagnostic"

    class _BinarySensorDeviceClass(StrEnum):
        CONNECTIVITY = "connectivity"
        DOOR = "door"
        GARAGE_DOOR = "garage_door"
        MOTION = "motion"
        WINDOW = "window"

    class _ButtonDeviceClass(StrEnum):
        IDENTIFY = "identify"
        RESTART = "restart"
        UPDATE = "update"

    class _CoverDeviceClass(StrEnum):
        BLIND = "blind"
        CURTAIN = "curtain"
        SHADE = "shade"

    class _SensorDeviceClass(StrEnum):
        BATTERY = "battery"
        HUMIDITY = "humidity"
        TEMPERATURE = "temperature"

    class _SensorStateClass(StrEnum):
        MEASUREMENT = "measurement"
        TOTAL = "total"
        TOTAL_INCREASING = "total_increasing"

    class _MediaPlayerDeviceClass(StrEnum):
        SPEAKER = "speaker"
        TV = "tv"

    class _ColorMode(StrEnum):
        ONOFF = "onoff"
        BRIGHTNESS = "brightness"

    class _HVACMode(StrEnum):
        OFF = "off"
        HEAT = "heat"
        COOL = "cool"
        HEAT_COOL = "heat_cool"

    class _HVACAction(StrEnum):
        OFF = "off"
        HEATING = "heating"
        COOLING = "cooling"
        IDLE = "idle"

    class _HomeAssistantError(Exception):
        pass

    class _TemplateError(Exception):
        pass

    def _slugify(text):
        return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")

    def _call_later(hass, delay, action):
        if hasattr(hass, "schedule_call_later"):
            return hass.schedule_call_later(delay, action)
        return lambda: None

    async def _async_load_platform(*args, **kwargs):
        return None

    async def _async_track_template_result(*args, **kwargs):
        return None

    ha = types.ModuleType("homeassistant")
    ha_const = types.ModuleType("homeassistant.const")
    ha_const.EVENT_HOMEASSISTANT_STOP = "homeassistant_stop"
    ha_const.CONF_NAME = "name"
    ha_const.CONF_VALUE_TEMPLATE = "value_template"
    ha_const.CONF_ATTRIBUTE = "attribute"
    ha_const.CONF_ENTITY_ID = "entity_id"
    ha_const.CONF_DEVICE_CLASS = "device_class"
    ha_const.CONF_UNIT_OF_MEASUREMENT = "unit_of_measurement"
    ha_const.CONF_TYPE = "type"
    ha_const.STATE_ON = "on"
    ha_const.STATE_OFF = "off"
    ha_const.CONF_SERVICE = "service"
    ha_const.CONF_SERVICE_DATA = "service_data"
    ha_const.EntityCategory = _EntityCategory

    ha_core = types.ModuleType("homeassistant.core")
    ha_core.callback = lambda fn: fn
    ha_core.Context = type("Context", (), {})

    ha_exc = types.ModuleType("homeassistant.exceptions")
    ha_exc.HomeAssistantError = _HomeAssistantError
    ha_exc.TemplateError = _TemplateError

    ha_helpers = types.ModuleType("homeassistant.helpers")
    ha_cv = types.ModuleType("homeassistant.helpers.config_validation")
    ha_cv.string = str
    ha_cv.port = int
    ha_cv.positive_int = int
    ha_cv.boolean = bool
    ha_cv.entity_id = str
    ha_cv.template = lambda v: v
    ha_cv.SCRIPT_SCHEMA = lambda v: v
    ha_cv.ensure_list = lambda v: v if isinstance(v, list) else [v]

    ha_discovery = types.ModuleType("homeassistant.helpers.discovery")
    ha_discovery.async_load_platform = _async_load_platform

    ha_entity = types.ModuleType("homeassistant.helpers.entity")
    ha_entity.Entity = _BaseEntity

    ha_event = types.ModuleType("homeassistant.helpers.event")
    ha_event.TrackTemplate = lambda tpl, variables=None: (tpl, variables)
    ha_event.async_track_template_result = _async_track_template_result
    ha_event.async_call_later = _call_later

    ha_script = types.ModuleType("homeassistant.helpers.script")
    ha_script.Script = type("Script", (), {"__init__": lambda self, *a, **kw: None})

    ha_template = types.ModuleType("homeassistant.helpers.template")
    ha_template.Template = type(
        "Template", (), {"__init__": lambda self, tpl, hass=None: None}
    )

    ha_util = types.ModuleType("homeassistant.util")
    ha_util.slugify = _slugify

    ha_comp = types.ModuleType("homeassistant.components")

    ha_bs = types.ModuleType("homeassistant.components.binary_sensor")
    ha_bs.BinarySensorDeviceClass = _BinarySensorDeviceClass
    ha_bs.BinarySensorEntity = type("BinarySensorEntity", (_BaseEntity,), {})

    ha_btn = types.ModuleType("homeassistant.components.button")
    ha_btn.ButtonDeviceClass = _ButtonDeviceClass
    ha_btn.ButtonEntity = type("ButtonEntity", (_BaseEntity,), {})

    ha_climate = types.ModuleType("homeassistant.components.climate")
    ha_climate.ClimateEntity = type("ClimateEntity", (_BaseEntity,), {})
    ha_climate.ClimateEntityFeature = type(
        "ClimateEntityFeature",
        (),
        {"FAN_MODE": 1, "TARGET_TEMPERATURE_RANGE": 2},
    )
    ha_climate_const = types.ModuleType("homeassistant.components.climate.const")
    ha_climate_const.HVACMode = _HVACMode
    ha_climate_const.HVACAction = _HVACAction
    ha_climate_const.FAN_ON = "on"
    ha_climate_const.FAN_AUTO = "auto"

    ha_cover = types.ModuleType("homeassistant.components.cover")
    ha_cover.CoverDeviceClass = _CoverDeviceClass
    ha_cover.CoverEntity = type("CoverEntity", (_BaseEntity,), {})
    ha_cover.CoverEntityFeature = type(
        "CoverEntityFeature",
        (),
        {"OPEN": 1, "CLOSE": 2, "SET_POSITION": 4, "STOP": 8},
    )

    ha_light = types.ModuleType("homeassistant.components.light")
    ha_light.ATTR_BRIGHTNESS = "brightness"
    ha_light.ColorMode = _ColorMode
    ha_light.LightEntity = type("LightEntity", (_BaseEntity,), {})

    ha_mp = types.ModuleType("homeassistant.components.media_player")
    ha_mp.MediaPlayerDeviceClass = _MediaPlayerDeviceClass
    ha_mp.MediaPlayerEntity = type("MediaPlayerEntity", (_BaseEntity,), {})
    ha_mp.MediaPlayerEntityFeature = type(
        "MediaPlayerEntityFeature",
        (),
        {
            "PAUSE": 1,
            "PLAY": 2,
            "STOP": 4,
            "SELECT_SOURCE": 8,
            "VOLUME_MUTE": 16,
            "VOLUME_SET": 32,
            "TURN_OFF": 64,
            "TURN_ON": 128,
            "VOLUME_STEP": 256,
        },
    )

    ha_sensor = types.ModuleType("homeassistant.components.sensor")
    ha_sensor.SensorDeviceClass = _SensorDeviceClass
    ha_sensor.SensorStateClass = _SensorStateClass
    ha_sensor.SensorEntity = type("SensorEntity", (_BaseEntity,), {})

    ha_switch = types.ModuleType("homeassistant.components.switch")
    ha_switch.SwitchEntity = type("SwitchEntity", (_BaseEntity,), {})

    sys.modules.update(
        {
            "homeassistant": ha,
            "homeassistant.const": ha_const,
            "homeassistant.core": ha_core,
            "homeassistant.exceptions": ha_exc,
            "homeassistant.helpers": ha_helpers,
            "homeassistant.helpers.config_validation": ha_cv,
            "homeassistant.helpers.discovery": ha_discovery,
            "homeassistant.helpers.entity": ha_entity,
            "homeassistant.helpers.event": ha_event,
            "homeassistant.helpers.script": ha_script,
            "homeassistant.helpers.template": ha_template,
            "homeassistant.util": ha_util,
            "homeassistant.components": ha_comp,
            "homeassistant.components.binary_sensor": ha_bs,
            "homeassistant.components.button": ha_btn,
            "homeassistant.components.climate": ha_climate,
            "homeassistant.components.climate.const": ha_climate_const,
            "homeassistant.components.cover": ha_cover,
            "homeassistant.components.light": ha_light,
            "homeassistant.components.media_player": ha_mp,
            "homeassistant.components.sensor": ha_sensor,
            "homeassistant.components.switch": ha_switch,
        }
    )
