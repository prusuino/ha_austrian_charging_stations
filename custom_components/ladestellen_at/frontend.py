"""Serving of the bundled Lovelace card.

The card file is served from this integration's frontend/ directory under a
static URL. Registering it as a Lovelace resource is deliberately left to the
user: an integration must not write into the Lovelace storage, which belongs
to the user's dashboard configuration. The README documents the one-time
registration.

The file is served with "Cache-Control: no-cache": the browser asks on every
page load whether it has changed, so an updated card arrives on its own,
without a version query string on the URL.
"""
from __future__ import annotations

from pathlib import Path

from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .static_files import async_serve_files

CARD_FILENAME = "austrian-charging-stations-card.js"
FILES_URL_BASE = f"/{DOMAIN}_files"
CARD_URL_BASE = f"{FILES_URL_BASE}/{CARD_FILENAME}"
_SERVED_FLAG = f"{DOMAIN}_card_served"


async def async_serve_card(hass: HomeAssistant) -> None:
    """Serve the bundled card under CARD_URL_BASE.

    Idempotent per HA run; safe to call from every config entry setup."""
    if hass.data.get(_SERVED_FLAG):
        return
    hass.data[_SERVED_FLAG] = True

    await async_serve_files(
        hass, FILES_URL_BASE, Path(__file__).parent / "frontend", files=[CARD_FILENAME]
    )
