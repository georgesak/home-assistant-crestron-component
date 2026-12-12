# Credit

Fork based on the great work by npope@, all credit to the original author. Please refer to the original README for more details on how to use this.

I updated the version to 1.0 to ensure continuity with the original project (which seems abandoned).

Below are the changes I added:

# Multiple Crestron hubs (connections)
Version `0.4` natively supports connecting to multiple Crestron processors/programs (e.g., your main AV program and a D3 lighting program) from a single `crestron` component—no need to duplicate the folder anymore.

Configure a list of hubs under `crestron:` with unique `name` and `port` values (single-hub mapping syntax without a list still works for backwards compatibility, and split Home Assistant packages work seamlessly as long as each package file uses list syntax):

```yaml
crestron:
  - name: default # optional; defaults to "default"
    port: 16384
    to_joins:
      ...
    from_joins:
      ...
  - name: d3
    port: 16385
    to_joins:
      ...
```

Entities and services accept an optional `hub:` option. Omitting `hub:` targets the `"default"` hub (or the first configured hub if `"default"` is not defined), so existing single-hub configs require no entity changes:

```yaml
light:
  - platform: crestron
    hub: d3
    name: "Master Georges"
    brightness_join: 201
    brightness_default: 25
```

> **Migrating from a duplicated component folder (e.g. `crestron_d3`):** Update your YAML from `crestron_d3:` / `platform: crestron_d3` to `crestron:` (list item `name: d3`) / `platform: crestron` + `hub: d3`, remove the old duplicated folder, and remove the orphaned `crestron_d3` entries from Home Assistant's entity registry (either via the UI or from `.storage/core.entity_registry` while Core is stopped) so your migrated entities keep their original entity IDs instead of getting `_2` suffixes.

# Manually setting joins
Added `crestron.set_digital`, `crestron.set_analog`, and `crestron.set_serial` to allow manually setting the value of a join from an automation or dashboard action.

For example, you can set this on a button to trigger a change of analog join 51 to value 2 when the button is pressed (pass `hub: d3` to target a non-default hub, or omit `hub:` to target the default hub):

```yaml
  tap_action:
      action: perform-action
      perform_action: crestron.set_analog
      data:
        hub: default # optional
        join: 51
        value_join: 2
```

Note: Make sure to set the Xsig option to 2 (propagates all data, even if the same value for a signal is received multiple times) otherwise setting the same value consecutively will not work.

# Improvements to the media player
- Added volume up/down functions that pulse a digital join
- Changed the mute function to be a toggle that pulses a digital join. This better suits my project

# Improvements to lights
- Change the divider to 257, allowing full range (0-255 -> 0-65535)
- Add a configurable `brightness_default` per light (defaults to `255` / 100%)
- Add `brightness_supported` (defaults to `true`); set `brightness_supported: false` for on/off loads (such as bathroom fans or switched outlets) to expose `ColorMode.ONOFF` instead of `ColorMode.BRIGHTNESS`

# Serial sensors
Sensors support reading Crestron serial joins via `serial_join:` (in addition to analog `value_join:`):

```yaml
sensor:
  - platform: crestron
    name: "Alarm Text Line 1"
    serial_join: 52
```

# Momentary buttons
Use the `button` platform to pulse a digital join high then low without needing a helper script (`pulse_duration` defaults to `0.2` seconds):

```yaml
button:
  - platform: crestron
    name: "Left Garage Door"
    press_join: 2001
    pulse_duration: 0.5
```

# Hub connectivity diagnostic sensor
Each configured hub automatically creates a diagnostic connectivity entity (`binary_sensor.crestron_hub_<name>`) showing whether the Crestron processor is currently connected, along with `hub`, `port`, and `peer` attributes.
