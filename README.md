# Oticat Cameras

A camera relay's cameras, motion and resource use in Home Assistant. **No live video**: watching a
camera is what [dom.oti.cat/cameras](https://dom.oti.cat/cameras) does, and this integration links
there from every device. What it brings into Home Assistant is everything an automation needs:

- **Motion** per camera, as the relay's own detector reports it (Reolink API, ONVIF events, or the
  DoorBird's push) — one `binary_sensor` per camera, plus `Recording` and `Last clip`.
- **The relay's health**: CPU and memory percentage, uptime, and the throughput it has been
  committed to against the capacity of its size, with an `Over capacity` problem flag.
- **A still picture** per camera, so dashboards have faces and `camera.snapshot` can keep a frame
  when motion fires.

Home Assistant's recorder draws the graphs and keeps the long-term statistics, so the CPU history
is the normal History panel with nothing to configure.

## Install

The relay address and its token are on dom.oti.cat, in Cameras. Add the integration, paste both,
and the relay's cameras appear as devices under the relay.

The token is a relay-scoped viewer token. When a relay is re-created, the entry asks for a new
token on its own (Settings › Devices & services › Oticat Cameras › Reauthenticate).

## Entities

| Device | Entity | |
|---|---|---|
| Relay | `sensor.<relay>_cpu` | CPU, % |
| | `sensor.<relay>_memory` | memory, % |
| | `sensor.<relay>_throughput_used` | allocation vs capacity, % |
| | `sensor.<relay>_throughput_allocated` | allocation, Mb/s |
| | `binary_sensor.<relay>_over_capacity` | on above 100 % |
| | `button.<relay>_open_cameras` | links to the cameras page |
| Camera | `binary_sensor.<camera>_motion` | motion right now |
| | `binary_sensor.<camera>_recording` | a clip is being written |
| | `sensor.<camera>_last_clip` | timestamp of the newest clip |
| | `camera.<camera>` | still picture, `camera.snapshot` |
| | `sensor.<camera>_motion_source` | `reolink`, `onvif`, `doorbird` or `none` |
| | `sensor.<camera>_retention` | days of clips kept |
| | `sensor.<camera>_last_error` | last ffmpeg/go2rtc error (disabled by default) |

Everything else — adding a camera, identifying it by IP, picking a brand, watching live, the day
timeline — is on the cameras page. The integration is a read-only window onto it.

## A motion automation

```yaml
trigger:
  - platform: state
    entity_id: binary_sensor.doorbird_motion
    to: "on"
action:
  - service: camera.snapshot
    target:
      entity_id: camera.doorbird
    data:
      filename: /config/www/doorbird.jpg
  - service: notify.mobile_app_phone
    data:
      message: Motion at the door
      data:
        image: /local/doorbird.jpg
```
