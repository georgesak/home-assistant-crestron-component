"""Platform for Crestron Media Player integration."""

import voluptuous as vol
import logging
import homeassistant.helpers.config_validation as cv
from homeassistant.util import slugify

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
)
from homeassistant.const import STATE_ON, STATE_OFF, CONF_NAME
from . import get_hub
from .const import (
    DOMAIN,
    DEFAULT_HUB,
    CONF_HUB,
    CONF_MUTE_JOIN,
    CONF_VOLUME_UP_JOIN,
    CONF_VOLUME_DOWN_JOIN,
    CONF_VOLUME_JOIN,
    CONF_PLAY_JOIN,
    CONF_PAUSE_JOIN,
    CONF_STOP_JOIN,
    CONF_SOURCE_NUM_JOIN,
    CONF_SOURCES,
)

_LOGGER = logging.getLogger(__name__)

SOURCES_SCHEMA = vol.Schema (
    {
        cv.positive_int: cv.string,
    }
)

PLATFORM_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_HUB): cv.string,
        vol.Required(CONF_NAME): cv.string,
        vol.Required(CONF_MUTE_JOIN): cv.positive_int,           
        vol.Required(CONF_VOLUME_UP_JOIN): cv.positive_int,           
        vol.Required(CONF_VOLUME_DOWN_JOIN): cv.positive_int,           
        vol.Required(CONF_SOURCE_NUM_JOIN): cv.positive_int,           
        vol.Required(CONF_VOLUME_JOIN): cv.positive_int,
        vol.Optional(CONF_PLAY_JOIN): cv.positive_int,
        vol.Optional(CONF_PAUSE_JOIN): cv.positive_int,
        vol.Optional(CONF_STOP_JOIN): cv.positive_int,
        vol.Required(CONF_SOURCES): SOURCES_SCHEMA,
    },
    extra=vol.ALLOW_EXTRA,
)

async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    hub = get_hub(hass, config.get(CONF_HUB))
    if hub is None:
        return
    entity = [CrestronRoom(hub, config)]
    async_add_entities(entity)


class CrestronRoom(MediaPlayerEntity):
    def __init__(self, hub, config):
        self._hub = hub
        self._name = config.get(CONF_NAME)
        self._device_class = MediaPlayerDeviceClass.SPEAKER
        self._play_join = config.get(CONF_PLAY_JOIN)
        self._pause_join = config.get(CONF_PAUSE_JOIN)
        self._stop_join = config.get(CONF_STOP_JOIN)
        self._supported_features = (
            MediaPlayerEntityFeature.SELECT_SOURCE
            | MediaPlayerEntityFeature.VOLUME_MUTE
            | MediaPlayerEntityFeature.VOLUME_SET
            | MediaPlayerEntityFeature.TURN_OFF
            | MediaPlayerEntityFeature.TURN_ON
            | MediaPlayerEntityFeature.VOLUME_STEP
        )
        if self._play_join is not None:
            self._supported_features |= MediaPlayerEntityFeature.PLAY
        if self._pause_join is not None:
            self._supported_features |= MediaPlayerEntityFeature.PAUSE
        if self._stop_join is not None:
            self._supported_features |= MediaPlayerEntityFeature.STOP
        self._mute_join = config.get(CONF_MUTE_JOIN)
        self._volume_up_join = config.get(CONF_VOLUME_UP_JOIN)
        self._volume_down_join = config.get(CONF_VOLUME_DOWN_JOIN)
        self._volume_join = config.get(CONF_VOLUME_JOIN)
        self._source_number_join = config.get(CONF_SOURCE_NUM_JOIN)
        self._sources = config.get(CONF_SOURCES)
        hub_name = config.get(CONF_HUB)
        if not hub_name or hub_name == DEFAULT_HUB:
            self._unique_id = slugify(f"{DOMAIN}_media_player_{self._name}")
        else:
            self._unique_id = slugify(f"{DOMAIN}_{hub_name}_media_player_{self._name}")

    async def async_added_to_hass(self):
        self._hub.register_callback(
            self.process_callback,
            joins={
                f"a{self._source_number_join}",
                f"d{self._mute_join}",
                f"a{self._volume_join}",
                "available",
            },
        )

    async def async_will_remove_from_hass(self):
        self._hub.remove_callback(self.process_callback)

    async def process_callback(self, cbtype, value):
        # _LOGGER.debug(f"process_callback: {self}")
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
    def device_class(self):
        return self._device_class

    @property
    def supported_features(self):
        return self._supported_features

    @property
    def source_list(self):
        return list(self._sources.values())

    @property
    def source(self):
        source_num = self._hub.get_analog(self._source_number_join)
        if source_num == 0:
            return None
        else:
            return self._sources.get(source_num, f"Source {source_num}")

    @property
    def state(self):
        if self._hub.get_analog(self._source_number_join) == 0:
            return STATE_OFF
        else:
            return STATE_ON

    @property
    def is_volume_muted(self):
        return self._hub.get_digital(self._mute_join)

    @property
    def volume_level(self):
        return self._hub.get_analog(self._volume_join) / 65535

    @property
    def unique_id(self):
        return self._unique_id

    async def async_mute_volume(self, mute):
        self._hub.set_digital(self._mute_join, 1)
        self._hub.set_digital(self._mute_join, 0)

    async def async_volume_up(self):
        self._hub.set_digital(self._volume_up_join, 1)
        self._hub.set_digital(self._volume_up_join, 0)

    async def async_volume_down(self):
        self._hub.set_digital(self._volume_down_join, 1)
        self._hub.set_digital(self._volume_down_join, 0)

    async def async_set_volume_level(self, volume):
        self._hub.set_analog(self._volume_join, int(volume * 65535))

    async def async_select_source(self, source):
        for input_num, name in self._sources.items():
            if name == source:
                self._hub.set_analog(self._source_number_join, input_num)

    async def async_turn_off(self):
        self._hub.set_analog(self._source_number_join, 0)

    async def async_turn_on(self):
        self._hub.set_analog(self._source_number_join, 1)

    async def async_media_play(self):
        if self._play_join is not None:
            self._hub.set_digital(self._play_join, 1)
            self._hub.set_digital(self._play_join, 0)

    async def async_media_pause(self):
        if self._pause_join is not None:
            self._hub.set_digital(self._pause_join, 1)
            self._hub.set_digital(self._pause_join, 0)

    async def async_media_stop(self):
        if self._stop_join is not None:
            self._hub.set_digital(self._stop_join, 1)
            self._hub.set_digital(self._stop_join, 0)
