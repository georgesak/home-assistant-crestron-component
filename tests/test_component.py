"""Unit tests for Crestron component helpers, schemas, and entities."""

import json
import os
import unittest

from tests.ha_stubs import install_ha_stubs

install_ha_stubs()

import voluptuous as vol  # noqa: E402
from homeassistant.components.binary_sensor import BinarySensorDeviceClass  # noqa: E402
from homeassistant.const import STATE_OFF, STATE_ON  # noqa: E402
from homeassistant.exceptions import TemplateError  # noqa: E402

import custom_components.crestron as crestron_init  # noqa: E402
from custom_components.crestron.button import CrestronButton  # noqa: E402
from custom_components.crestron.const import (  # noqa: E402
    CONF_HUB,
    CONF_PORT,
    CONF_PRESS_JOIN,
    CONF_PULSE_DURATION,
    DEFAULT_HUB,
    DOMAIN,
    HUBS,
)
from custom_components.crestron.entity import CrestronEntity, parse_enum  # noqa: E402
from custom_components.crestron.sensor import _validate_sensor_joins  # noqa: E402

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _DummyHub:
    def __init__(self, available=True):
        self._available = available
        self.digital = []
        self.analog = []
        self.serial = []
        self.callbacks = []

    def is_available(self):
        return self._available

    def register_callback(self, cb, joins=None):
        self.callbacks.append((cb, joins))

    def remove_callback(self, cb):
        self.callbacks = [(c, j) for c, j in self.callbacks if c != cb]

    def set_digital(self, join, val):
        self.digital.append((join, val))

    def set_analog(self, join, val):
        self.analog.append((join, val))

    def set_serial(self, join, val):
        self.serial.append((join, val))


class _FakeHass:
    def __init__(self):
        self.data = {}
        self.scheduled = []

    def schedule_call_later(self, delay, action):
        entry = {"delay": delay, "action": action, "cancelled": False}
        self.scheduled.append(entry)

        def _cancel():
            entry["cancelled"] = True

        return _cancel


class TestComponentHelpers(unittest.TestCase):
    def test_validate_unique_hubs(self):
        valid = [
            {"name": "default", CONF_PORT: 16384},
            {"name": "d3", CONF_PORT: 16385},
        ]
        self.assertEqual(crestron_init._validate_unique_hubs(valid), valid)

        with self.assertRaises(vol.Invalid):
            crestron_init._validate_unique_hubs(
                [{"name": "d3", CONF_PORT: 16384}, {"name": "d3", CONF_PORT: 16385}]
            )

        with self.assertRaises(vol.Invalid):
            crestron_init._validate_unique_hubs(
                [{"name": "av3", CONF_PORT: 16384}, {"name": "d3", CONF_PORT: 16384}]
            )

    def test_get_hub(self):
        hass = _FakeHass()
        self.assertIsNone(crestron_init.get_hub(hass))

        hub_default = _DummyHub()
        hub_d3 = _DummyHub()
        hass.data[DOMAIN] = {
            HUBS: {"default": hub_default, "d3": hub_d3},
            DEFAULT_HUB: "default",
        }
        self.assertIs(crestron_init.get_hub(hass), hub_default)
        self.assertIs(crestron_init.get_hub(hass, "default"), hub_default)
        self.assertIs(crestron_init.get_hub(hass, "d3"), hub_d3)
        self.assertIsNone(crestron_init.get_hub(hass, "missing"))

    def test_crestron_entity_unique_id_and_parse_enum(self):
        hub = _DummyHub()
        ent_default = CrestronEntity(hub, {"name": "Living Room"}, "light")
        ent_explicit_default = CrestronEntity(
            hub, {"name": "Living Room", CONF_HUB: "default"}, "light"
        )
        ent_d3 = CrestronEntity(
            hub, {"name": "Living Room", CONF_HUB: "d3"}, "light"
        )
        self.assertEqual(ent_default.unique_id, "crestron_light_living_room")
        self.assertEqual(ent_explicit_default.unique_id, "crestron_light_living_room")
        self.assertEqual(ent_d3.unique_id, "crestron_d3_light_living_room")
        self.assertFalse(ent_default.should_poll)
        self.assertTrue(ent_default.available)

        self.assertIsNone(
            parse_enum(BinarySensorDeviceClass, "none", "device_class", "Test")
        )
        self.assertEqual(
            parse_enum(BinarySensorDeviceClass, "motion", "device_class", "Test"),
            BinarySensorDeviceClass.MOTION,
        )
        self.assertEqual(
            parse_enum(
                BinarySensorDeviceClass,
                "not_a_real_class",
                "device_class",
                "Test",
                default=BinarySensorDeviceClass.DOOR,
            ),
            BinarySensorDeviceClass.DOOR,
        )

    def test_validate_sensor_joins(self):
        self.assertEqual(
            _validate_sensor_joins({"name": "Analog", "value_join": 10})["value_join"],
            10,
        )
        self.assertEqual(
            _validate_sensor_joins({"name": "Serial", "serial_join": 52})["serial_join"],
            52,
        )
        with self.assertRaises(vol.Invalid):
            _validate_sensor_joins({"name": "Neither"})
        with self.assertRaises(vol.Invalid):
            _validate_sensor_joins({"name": "Both", "value_join": 1, "serial_join": 2})

    def test_send_join_value(self):
        hub_wrapper = object.__new__(crestron_init.CrestronHub)
        hub_wrapper.name = "test"
        hub_wrapper.hub = _DummyHub()

        hub_wrapper._send_join_value("d10", STATE_ON, "test")
        hub_wrapper._send_join_value("d10", STATE_OFF, "test")
        hub_wrapper._send_join_value("d11", "True", "test")
        hub_wrapper._send_join_value("d11", False, "test")
        hub_wrapper._send_join_value("a20", "42.9", "test")
        hub_wrapper._send_join_value("a20", "unavailable", "test")  # ignored safely
        hub_wrapper._send_join_value("s30", 123, "test")
        hub_wrapper._send_join_value("s31", TemplateError("boom"), "test")
        hub_wrapper._send_join_value("s32", "None", "test")

        self.assertEqual(
            hub_wrapper.hub.digital,
            [(10, True), (10, False), (11, True), (11, False)],
        )
        self.assertEqual(hub_wrapper.hub.analog, [(20, 42)])
        self.assertEqual(hub_wrapper.hub.serial, [(30, "123")])

    def test_metadata_files(self):
        manifest_path = os.path.join(
            REPO_ROOT, "custom_components", "crestron", "manifest.json"
        )
        with open(manifest_path, encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertEqual(manifest["domain"], "crestron")
        self.assertEqual(manifest["iot_class"], "local_push")
        self.assertIn("version", manifest)

        hacs_path = os.path.join(REPO_ROOT, "hacs.json")
        with open(hacs_path, encoding="utf-8") as f:
            hacs = json.load(f)
        self.assertTrue(hacs["render_readme"])

        try:
            import yaml
        except ImportError:
            return
        services_path = os.path.join(
            REPO_ROOT, "custom_components", "crestron", "services.yaml"
        )
        with open(services_path, encoding="utf-8") as f:
            services = yaml.safe_load(f)
        self.assertEqual(set(services.keys()), {"set_digital", "set_analog", "set_serial"})


class TestButtonEntity(unittest.IsolatedAsyncioTestCase):
    async def test_button_pulse_and_repress_cancellation(self):
        hass = _FakeHass()
        hub = _DummyHub()
        btn = CrestronButton(
            hub,
            {
                "name": "Garage Pulse",
                CONF_PRESS_JOIN: 2001,
                CONF_PULSE_DURATION: 0.5,
            },
        )
        btn.hass = hass

        await btn.async_press()
        self.assertEqual(hub.digital, [(2001, True)])
        self.assertEqual(len(hass.scheduled), 1)
        self.assertEqual(hass.scheduled[0]["delay"], 0.5)
        self.assertFalse(hass.scheduled[0]["cancelled"])

        # Rapid re-press cancels previous timer and schedules a fresh one
        await btn.async_press()
        self.assertTrue(hass.scheduled[0]["cancelled"])
        self.assertEqual(len(hass.scheduled), 2)
        self.assertEqual(hub.digital, [(2001, True), (2001, True)])

        # Firing second timer resets join low
        hass.scheduled[1]["action"](None)
        self.assertEqual(hub.digital, [(2001, True), (2001, True), (2001, False)])

        # Zero-duration pulse sends high then low immediately without timer
        btn_instant = CrestronButton(
            hub,
            {
                "name": "Instant",
                CONF_PRESS_JOIN: 2002,
                CONF_PULSE_DURATION: 0.0,
            },
        )
        btn_instant.hass = hass
        await btn_instant.async_press()
        self.assertEqual(hub.digital[-2:], [(2002, True), (2002, False)])
        self.assertEqual(len(hass.scheduled), 2)


if __name__ == "__main__":
    unittest.main()
