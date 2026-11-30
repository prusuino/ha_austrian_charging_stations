"""The bundled card: served under its documented URL and checked by the
browser for a new version on every page load."""
from __future__ import annotations

from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.ladestellen_at.frontend import CARD_URL_BASE, async_serve_card


async def test_card_is_checked_on_every_load(hass: HomeAssistant, hass_client_no_auth) -> None:
    assert await async_setup_component(hass, "http", {})
    await async_serve_card(hass)
    client = await hass_client_no_auth()

    assert CARD_URL_BASE == "/ladestellen_at_files/austrian-charging-stations-card.js"
    card = await client.get(CARD_URL_BASE)
    assert card.status == 200
    assert card.headers["Cache-Control"] == "no-cache"
    assert "austrian-charging-stations-card" in await card.text()

    # nothing but the card is reachable below the URL base
    assert (await client.get("/ladestellen_at_files/other.js")).status == 404


async def test_card_is_served_once_per_run(hass: HomeAssistant) -> None:
    with patch("custom_components.ladestellen_at.frontend.async_serve_files") as serve:
        await async_serve_card(hass)
        await async_serve_card(hass)
    assert serve.call_count == 1
