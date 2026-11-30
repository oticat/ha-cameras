"""Constants for Oticat Cameras."""

from __future__ import annotations

DOMAIN = "oticat_cameras"

CONF_URL = "url"
CONF_TOKEN = "token"
CONF_NAME = "name"

CONF_SCAN_INTERVAL = "scan_interval"
CONF_PICTURES = "pictures"

DEFAULT_SCAN_INTERVAL = 15
DEFAULT_PICTURES = True

# Where the camera page lives. The relay is a media server with a control API; everything the
# customer actually does with the cameras — adding one, identifying it by IP, picking a brand,
# watching it live, browsing the timeline — happens here, and this integration links to it rather
# than reimplementing a worse copy. Every device card carries it as its configuration link.
CAMERAS_URL = "https://dom.oti.cat/cameras"

# What a camera's motion source can be in the relay's config. "always" is a recording mode, not a
# motion source, so it does not appear here.
MOTION_SOURCES = ["reolink", "onvif", "doorbird", "none"]
