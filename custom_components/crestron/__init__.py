"""The Crestron Integration Component"""

import logging

import voluptuous as vol

import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.event import TrackTemplate, async_track_template_result
from homeassistant.helpers.template import Template
from homeassistant.helpers.script import Script
from homeassistant.core import callback, Context
from homeassistant.exceptions import HomeAssistantError
from homeassistant.const import (
    EVENT_HOMEASSISTANT_STOP,
    CONF_NAME,
    CONF_VALUE_TEMPLATE,
    CONF_ATTRIBUTE,
    CONF_ENTITY_ID,
    STATE_ON,
    STATE_OFF,
    CONF_SERVICE,
    CONF_SERVICE_DATA,
)

from .crestron import CrestronXsig
from .const import (
    CONF_PORT,
    CONF_HUB,
    HUB,
    HUBS,
    DEFAULT_HUB,
    DOMAIN,
    CONF_JOIN,
    CONF_SCRIPT,
    CONF_TO_HUB,
    CONF_FROM_HUB,
    CONF_VALUE_JOIN,
    CONF_SET_DIGITAL,
    CONF_SET_ANALOG,
    CONF_SET_SERIAL,
)

_LOGGER = logging.getLogger(__name__)

TO_JOINS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_JOIN): cv.string,
        vol.Optional(CONF_ENTITY_ID): cv.entity_id,
        vol.Optional(CONF_ATTRIBUTE): cv.string,
        vol.Optional(CONF_VALUE_TEMPLATE): cv.template,
    }
)

FROM_JOINS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_JOIN): cv.string,
        vol.Required(CONF_SCRIPT): cv.SCRIPT_SCHEMA,
    }
)

HUB_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_NAME, default=DEFAULT_HUB): cv.string,
        vol.Required(CONF_PORT): cv.port,
        vol.Optional(CONF_TO_HUB): vol.All(cv.ensure_list, [TO_JOINS_SCHEMA]),
        vol.Optional(CONF_FROM_HUB): vol.All(cv.ensure_list, [FROM_JOINS_SCHEMA]),
    }
)


def _validate_unique_hubs(hubs):
    """Ensure configured Crestron hubs have unique names and ports."""
    names = set()
    ports = set()
    for hub in hubs:
        name = hub[CONF_NAME]
        port = hub[CONF_PORT]
        if name in names:
            raise vol.Invalid(f"Duplicate crestron hub name: {name}")
        if port in ports:
            raise vol.Invalid(f"Duplicate crestron hub port: {port}")
        names.add(name)
        ports.add(port)
    return hubs


CONFIG_SCHEMA = vol.Schema(
    {
        DOMAIN: vol.All(cv.ensure_list, [HUB_SCHEMA], _validate_unique_hubs),
    },
    extra=vol.ALLOW_EXTRA,
)

SET_DIGITAL_SCHEME = vol.Schema(
    {
        vol.Optional(CONF_HUB): cv.string,
        vol.Required(CONF_JOIN): cv.positive_int,
        vol.Required(CONF_VALUE_JOIN): cv.boolean,
    }
)

SET_ANALOG_SCHEME = vol.Schema(
    {
        vol.Optional(CONF_HUB): cv.string,
        vol.Required(CONF_JOIN): cv.positive_int,
        vol.Required(CONF_VALUE_JOIN): int,
    }
)

SET_SERIAL_SCHEME = vol.Schema(
    {
        vol.Optional(CONF_HUB): cv.string,
        vol.Required(CONF_JOIN): cv.positive_int,
        vol.Required(CONF_VALUE_JOIN): cv.string,
    }
)


def get_hub(hass, hub_name=None):
    """Resolve a configured CrestronXsig hub by name, or fall back to the default hub."""
    domain_data = hass.data.get(DOMAIN)
    if not domain_data:
        _LOGGER.error("Crestron component is not configured")
        return None
    name = hub_name or domain_data[DEFAULT_HUB]
    hub = domain_data[HUBS].get(name)
    if hub is None:
        available = ", ".join(domain_data[HUBS].keys())
        _LOGGER.error(
            f"Unknown Crestron hub '{name}'. Available hubs: {available}"
        )
        return None
    return hub


async def async_setup(hass, config):
    """Set up the crestron component."""
    hub_configs = config.get(DOMAIN)
    if hub_configs is not None:
        default_hub = (
            DEFAULT_HUB
            if any(c[CONF_NAME] == DEFAULT_HUB for c in hub_configs)
            else hub_configs[0][CONF_NAME]
        )
        hass.data[DOMAIN] = {
            HUBS: {},
            DEFAULT_HUB: default_hub,
        }

        hubs = []
        for hub_cfg in hub_configs:
            hub = CrestronHub(hass, hub_cfg)
            hass.data[DOMAIN][HUBS][hub.name] = hub.hub
            await hub.start()
            hubs.append(hub)

        hass.data[DOMAIN][HUB] = hass.data[DOMAIN][HUBS][default_hub]

        async def async_stop(event):
            for hub in hubs:
                await hub.stop()

        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, async_stop)

        async def async_set_digital(call):
            hub = get_hub(hass, call.data.get(CONF_HUB))
            if hub is None:
                raise HomeAssistantError(
                    f"Unknown Crestron hub: {call.data.get(CONF_HUB)}"
                )
            _LOGGER.debug(
                f"async_service_callback setting digital join {call.data[CONF_JOIN]} to {call.data[CONF_VALUE_JOIN]}"
            )
            hub.set_digital(call.data[CONF_JOIN], call.data[CONF_VALUE_JOIN])

        hass.services.async_register(
            DOMAIN,
            CONF_SET_DIGITAL,
            async_set_digital,
            schema=SET_DIGITAL_SCHEME,
        )

        async def async_set_analog(call):
            hub = get_hub(hass, call.data.get(CONF_HUB))
            if hub is None:
                raise HomeAssistantError(
                    f"Unknown Crestron hub: {call.data.get(CONF_HUB)}"
                )
            _LOGGER.debug(
                f"async_service_callback setting analog join {call.data[CONF_JOIN]} to {call.data[CONF_VALUE_JOIN]}"
            )
            hub.set_analog(call.data[CONF_JOIN], call.data[CONF_VALUE_JOIN])

        hass.services.async_register(
            DOMAIN,
            CONF_SET_ANALOG,
            async_set_analog,
            schema=SET_ANALOG_SCHEME,
        )

        async def async_set_serial(call):
            hub = get_hub(hass, call.data.get(CONF_HUB))
            if hub is None:
                raise HomeAssistantError(
                    f"Unknown Crestron hub: {call.data.get(CONF_HUB)}"
                )
            _LOGGER.debug(
                f"async_service_callback setting serial join {call.data[CONF_JOIN]} to {call.data[CONF_VALUE_JOIN]}"
            )
            hub.set_serial(call.data[CONF_JOIN], str(call.data[CONF_VALUE_JOIN]))

        hass.services.async_register(
            DOMAIN,
            CONF_SET_SERIAL,
            async_set_serial,
            schema=SET_SERIAL_SCHEME,
        )

    return True


class CrestronHub:
    """Wrapper for the CrestronXsig library."""

    def __init__(self, hass, config):
        self.hass = hass
        self.name = config[CONF_NAME]
        self.hub = CrestronXsig(self.name)
        self.port = config.get(CONF_PORT)
        self.context = Context()
        self.to_hub = {}
        self.from_hub = []
        self.tracker = None
        self.hub.register_sync_all_joins_callback(self.sync_joins_to_hub)
        if CONF_TO_HUB in config:
            track_templates = []
            for entity in config[CONF_TO_HUB]:
                template_string = None
                if CONF_VALUE_TEMPLATE in entity:
                    template = entity[CONF_VALUE_TEMPLATE]
                    self.to_hub[entity[CONF_JOIN]] = template
                    track_templates.append(TrackTemplate(template, None))
                elif CONF_ATTRIBUTE in entity and CONF_ENTITY_ID in entity:
                    template_string = (
                        "{{state_attr('"
                        + entity[CONF_ENTITY_ID]
                        + "','"
                        + entity[CONF_ATTRIBUTE]
                        + "')}}"
                    )
                    template = Template(template_string, hass)
                    self.to_hub[entity[CONF_JOIN]] = template
                    track_templates.append(TrackTemplate(template, None))
                elif CONF_ENTITY_ID in entity:
                    template_string = "{{states('" + entity[CONF_ENTITY_ID] + "')}}"
                    template = Template(template_string, hass)
                    self.to_hub[entity[CONF_JOIN]] = template
                    track_templates.append(TrackTemplate(template, None))
            self.tracker = async_track_template_result(
                self.hass, track_templates, self.template_change_callback
            )
        if CONF_FROM_HUB in config:
            self.from_hub = config[CONF_FROM_HUB]
            self.hub.register_callback(self.join_change_callback)

    async def start(self):
        await self.hub.listen(self.port)

    async def stop(self):
        """Remove callback(s) and template trackers."""
        self.hub.remove_callback(self.join_change_callback)
        if self.tracker:
            self.tracker.async_remove()
        await self.hub.stop()

    async def join_change_callback(self, cbtype, value):
        """Call service for tracked join change (from_hub)."""
        _LOGGER.debug(
            f"[{self.name}] join_change_callback start for join {cbtype} = {value}"
        )
        for join in self.from_hub:
            if cbtype == join[CONF_JOIN]:
                # For digital joins, ignore on>off transitions (avoids double calls to service for momentary presses)
                if cbtype[:1] == "d" and value == "0":
                    pass
                else:
                    if CONF_SERVICE in join and CONF_SERVICE_DATA in join:
                        data = dict(join[CONF_SERVICE_DATA])
                        _LOGGER.debug(
                            f"[{self.name}] join_change_callback calling service {join[CONF_SERVICE]} with data = {data} from join {cbtype} = {value}"
                        )
                        domain, service = join[CONF_SERVICE].split(".")
                        await self.hass.services.async_call(domain, service, data)
                    elif CONF_SCRIPT in join:
                        sequence = join[CONF_SCRIPT]
                        script = Script(
                            self.hass, sequence, "Crestron Join Change", DOMAIN
                        )
                        await script.async_run({"value": value}, self.context)
                        _LOGGER.debug(
                            f"[{self.name}] join_change_callback calling script {join[CONF_SCRIPT]} from join {cbtype} = {value}"
                        )
        _LOGGER.debug(
            f"[{self.name}] join_change_callback end for join {cbtype} = {value}"
        )

    @callback
    def template_change_callback(self, event, updates):
        """Set join from value_template (to_hub)."""
        if self.hub.is_available() is False:
            return
        for track_template_result in updates:
            update_result = track_template_result.result
            update_template = track_template_result.template
            if update_result != "None":
                for join, template in self.to_hub.items():
                    if template == update_template:
                        _LOGGER.debug(
                            f"[{self.name}] processing template_change_callback for join {join} with result {update_result}"
                        )
                        # Digital Join
                        if join[:1] == "d":
                            value = None
                            if update_result == STATE_ON or update_result == "True" or update_result is True:
                                value = True
                            elif update_result == STATE_OFF or update_result == "False" or update_result is False:
                                value = False
                            if value is not None:
                                _LOGGER.debug(
                                    f"[{self.name}] template_change_callback setting digital join {int(join[1:])} to {value}"
                                )
                                self.hub.set_digital(int(join[1:]), value)
                        # Analog Join
                        if join[:1] == "a":
                            _LOGGER.debug(
                                f"[{self.name}] template_change_callback setting analog join {int(join[1:])} to {int(update_result)}"
                            )
                            self.hub.set_analog(int(join[1:]), int(update_result))
                        # Serial Join
                        if join[:1] == "s":
                            _LOGGER.debug(
                                f"[{self.name}] template_change_callback setting serial join {int(join[1:])} to {str(update_result)}"
                            )
                            self.hub.set_serial(int(join[1:]), str(update_result))

    async def sync_joins_to_hub(self):
        _LOGGER.debug(f"[{self.name}] Syncing joins to control system")
        for join, template in self.to_hub.items():
            result = template.async_render()
            # Digital Join
            if join[:1] == "d":
                value = None
                if result == STATE_ON or result == "True" or result is True:
                    value = True
                elif result == STATE_OFF or result == "False" or result is False:
                    value = False
                if value is not None:
                    _LOGGER.debug(
                        f"[{self.name}] sync_joins_to_hub setting digital join {int(join[1:])} to {value}"
                    )
                    self.hub.set_digital(int(join[1:]), value)
            # Analog Join
            if join[:1] == "a":
                if result != "None" and result is not None:
                    _LOGGER.debug(f"[{self.name}] sync_joins_to_hub setting analog join {int(join[1:])} to {int(result)}")
                    self.hub.set_analog(int(join[1:]), int(result))
            # Serial Join
            if join[:1] == "s":
                if result != "None" and result is not None:
                    _LOGGER.debug(f"[{self.name}] sync_joins_to_hub setting serial join {int(join[1:])} to {str(result)}")
                    self.hub.set_serial(int(join[1:]), str(result))
