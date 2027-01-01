"""Config flow, the less travelled paths: a favorite confirmed by its id, a
single charge point from the list, failures of the service on both favorite
paths, reconfiguring a favorite, and the check of a replacement key."""
from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ladestellen_at.config_flow import CONF_FAVORITE_SCOPE, MODE_FAVORITE, SCOPE_SINGLE
from custom_components.ladestellen_at.const import (
    API_BASE,
    API_REFERER,
    CONF_API_KEY,
    CONF_ENTRY_TYPE,
    CONF_FAVORITE_NAME,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_MIN_POWER_KW,
    CONF_RADIUS_KM,
    CONF_STATION_ID,
    DOMAIN,
    ENTRY_TYPE_FAVORITE,
    ENTRY_TYPE_RADIUS,
)

from .test_config_flow import FLOW, STATION_JSON, _AuthError, _mode, fake_api  # noqa: F401 - fake_api is a fixture
from .test_entries import RADIUS, SITE, SITE_URL

E1, E2 = "AT*DAE*E0001", "AT*DAE*E0002"
BY_ID = {CONF_API_KEY: "key-1", CONF_STATION_ID: E1}
NEARBY = {CONF_API_KEY: "key-1", CONF_STATION_ID: "", CONF_LATITUDE: 47.07, CONF_LONGITUDE: 15.44, CONF_RADIUS_KM: 5}
SETUP = "custom_components.ladestellen_at.async_setup_entry"


def _favorite(hass: HomeAssistant, evse_id: str) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=f"favorite_{evse_id}", title=evse_id,
        data={CONF_ENTRY_TYPE: ENTRY_TYPE_FAVORITE, CONF_API_KEY: "old", CONF_STATION_ID: evse_id, CONF_FAVORITE_NAME: None},
    )
    entry.add_to_hass(hass)
    return entry


async def _reconfigure(hass: HomeAssistant, entry: MockConfigEntry) -> dict:
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )


async def test_favorite_by_id_at_a_single_charge_point_site_is_confirmed(hass: HomeAssistant, enable_custom_integrations, fake_api) -> None:
    result = await _mode(hass, MODE_FAVORITE)
    lone = {**STATION_JSON, "points": STATION_JSON["points"][:1]}
    with patch(FLOW + "async_find_station_by_evse_id", return_value=lone):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], BY_ID)
    assert result["step_id"] == "favorite_confirm"
    what = result["description_placeholders"]["what"]
    assert E1 in what and "Parkplatz Hauptplatz · Graz" in what
    with patch(SETUP, return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_FAVORITE_NAME: " Arbeit "})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_ENTRY_TYPE: ENTRY_TYPE_FAVORITE, CONF_API_KEY: "key-1", CONF_STATION_ID: E1, CONF_FAVORITE_NAME: "Arbeit"}
    assert "Arbeit" in result["title"]


async def test_a_station_found_without_the_charge_point_is_a_field_error(hass: HomeAssistant, enable_custom_integrations, fake_api) -> None:
    result = await _mode(hass, MODE_FAVORITE)
    with patch(FLOW + "async_find_station_by_evse_id", return_value={**STATION_JSON, "points": STATION_JSON["points"][1:]}):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], BY_ID)
    assert (result["type"], result["errors"]) == (FlowResultType.FORM, {CONF_STATION_ID: "station_not_found"})


@pytest.mark.parametrize(("failure", "error"), [(_AuthError(), "invalid_auth"), (OSError("down"), "cannot_connect")])
@pytest.mark.parametrize(("user_input", "read"), [(BY_ID, "async_find_station_by_evse_id"), (NEARBY, "async_fetch_stations")])
async def test_failures_on_both_favorite_paths(
    hass: HomeAssistant, enable_custom_integrations, fake_api, user_input, read, failure, error
) -> None:
    result = await _mode(hass, MODE_FAVORITE)
    with patch(FLOW + read, side_effect=failure):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], user_input)
    assert (result["type"], result["step_id"], result["errors"]) == (FlowResultType.FORM, "favorite", {"base": error})


async def test_a_single_charge_point_picked_near_a_location(hass: HomeAssistant, enable_custom_integrations, fake_api) -> None:
    result = await _mode(hass, MODE_FAVORITE)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {**NEARBY, CONF_MIN_POWER_KW: 50})
    assert result["description_placeholders"] == {"count": "1"}  # the 22 kW one is filtered out
    options = result["data_schema"].schema[CONF_STATION_ID].config["options"]
    assert [option["value"] for option in options] == ["LOCATION:AT/DAE/S77", E1]
    with patch(SETUP, return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_STATION_ID: E1, CONF_FAVORITE_NAME: "Eins"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert (result["data"][CONF_STATION_ID], result["data"][CONF_FAVORITE_NAME]) == (E1, "Eins")


async def test_reconfigure_a_favorite_to_another_charge_point(hass: HomeAssistant, enable_custom_integrations, fake_api) -> None:
    entry = _favorite(hass, E2)
    registry = er.async_get(hass)
    old = registry.async_get_or_create("sensor", DOMAIN, f"{entry.entry_id}_status", config_entry=entry, suggested_object_id="old_favorite")
    with patch(SETUP, return_value=True):
        result = await _reconfigure(hass, entry)
        assert result["step_id"] == "favorite"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], BY_ID)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_FAVORITE_SCOPE: SCOPE_SINGLE})
        await hass.async_block_till_done()
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "reconfigure_successful")
    assert (entry.unique_id, entry.data[CONF_STATION_ID], entry.data[CONF_API_KEY]) == (f"favorite_{E1}", E1, "key-1")
    # The sensor has the same unique id for the new charge point: its row,
    # and with it the entity id, stays.
    assert registry.async_get(old.entity_id) is not None


async def test_reconfigure_cannot_take_the_place_of_another_entry(hass: HomeAssistant, enable_custom_integrations, fake_api) -> None:
    _favorite(hass, E1)
    entry = _favorite(hass, E2)
    result = await _reconfigure(hass, entry)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], BY_ID)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_FAVORITE_SCOPE: SCOPE_SINGLE})
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "already_configured")
    assert entry.data[CONF_STATION_ID] == E2


async def test_reconfigure_with_unchanged_values_keeps_the_entities(hass: HomeAssistant, enable_custom_integrations, fake_api) -> None:
    place = {CONF_LATITUDE: 47.07, CONF_LONGITUDE: 15.44}
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="radius_47.07_15.44_15.0", title="Radius",
        data={CONF_ENTRY_TYPE: ENTRY_TYPE_RADIUS, CONF_API_KEY: "old", **place, CONF_RADIUS_KM: 15.0},
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    kept = registry.async_get_or_create("sensor", DOMAIN, f"{entry.entry_id}_free", config_entry=entry)
    with patch(SETUP, return_value=True):
        result = await _reconfigure(hass, entry)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "key-2", **place, CONF_RADIUS_KM: 15})
        await hass.async_block_till_done()
    assert (result["reason"], entry.data[CONF_API_KEY]) == ("reconfigure_successful", "key-2")
    assert registry.async_get(kept.entity_id) is not None


@pytest.mark.parametrize(("data", "url", "answer"), [
    (RADIUS, f"{API_BASE}/search", []),
    ({CONF_ENTRY_TYPE: ENTRY_TYPE_FAVORITE, CONF_API_KEY: "old", CONF_STATION_ID: E1}, f"{API_BASE}/search/stations", {"stations": []}),
    (SITE, SITE_URL, {}),
])
async def test_a_replacement_key_is_checked_with_the_request_of_the_entry(
    hass: HomeAssistant, aioclient_mock, enable_custom_integrations, data, url, answer
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title="Test", data=data)
    entry.add_to_hass(hass)
    aioclient_mock.get(url, status=401)
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "wrong"})
    assert result["errors"] == {"base": "invalid_auth"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(url, status=500)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "new"})
    assert result["errors"] == {"base": "cannot_connect"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(url, json=answer)
    aioclient_mock.get(f"{SITE_URL}/points", json=[])
    with patch(SETUP, return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "new"})
        await hass.async_block_till_done()
    assert (result["reason"], entry.data[CONF_API_KEY]) == ("reauth_successful", "new")
    headers = aioclient_mock.mock_calls[0][3]
    assert (headers["apiKey"], headers["Referer"]) == ("new", API_REFERER)
