"""Reconfigure of complete entries: what stays in the entity registry when the
radius, the centre or the favorite changes. The unique ids of the entities
start with the config entry id, so the entities keep their entity ids, names,
settings and history; only what the new selection no longer has is removed.
The answers of ladestellen.at are faked."""
from __future__ import annotations

from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ladestellen_at.config_flow import CONF_FAVORITE_SCOPE, CONF_MODE, MODE_RADIUS, SCOPE_SINGLE, SCOPE_SITE
from custom_components.ladestellen_at.const import (
    CONF_API_KEY,
    CONF_ENTRY_TYPE,
    CONF_FAVORITE_NAME,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_PLUG_TYPE_SENSORS,
    CONF_RADIUS_KM,
    CONF_STATION_ID,
    CONF_STATION_LOCATION_ID,
    DOMAIN,
    ENTRY_TYPE_FAVORITE,
    ENTRY_TYPE_FAVORITE_LOCATION,
)
from custom_components.ladestellen_at.coordinator import _parse_point
from custom_components.ladestellen_at.localization import t

from .test_config_flow import FLOW
from .test_entries import RADIUS, _entry, _point, _setup
from .test_lifecycle import CCS, SEARCH_URL, _serve_radius, _site, _sites
from .test_logic import STATION

COORD = "custom_components.ladestellen_at.coordinator."
SETUP = "custom_components.ladestellen_at.async_setup_entry"
PLACE = {CONF_API_KEY: "key", CONF_LATITUDE: 47.07, CONF_LONGITUDE: 15.44}

# Two favorite sites, as the registry search answers. The first one has a
# CHAdeMO charge point, the second has none.
MITTE = {**STATION, "points": [_point("E1"), _point("E2", "CHARGING", "CHADEMO")]}
WEST = {**STATION, "stationId": "S88", "label": "Raststation West", "points": [_point("W1"), _point("W2"), _point("W3", "CHARGING")]}
SITES = {
    f"AT/DAE/{station['stationId']}": {point["evseId"]: _parse_point(station, point) for point in station["points"]}
    for station in (MITTE, WEST)
}
CHARGE_POINTS = {evse_id: point for site in SITES.values() for evse_id, point in site.items()}


def _rows(hass: HomeAssistant, entry: MockConfigEntry, *, markers: bool = False) -> dict[str, str]:
    """Unique id -> entity id of the entry's registry rows, with or without the map markers."""
    return {
        row.unique_id: row.entity_id
        for row in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if (row.domain == "geo_location") == markers
    }


def _removed(hass: HomeAssistant) -> list[str]:
    """The entity ids whose registry row is removed from now on. A removed
    row that is registered again gets its entity id back from Home Assistant,
    so the rows alone do not show whether one was removed in between."""
    removed: list[str] = []
    hass.bus.async_listen(
        er.EVENT_ENTITY_REGISTRY_UPDATED,
        lambda event: removed.append(event.data["entity_id"]) if event.data["action"] == "remove" else None,
    )
    return removed


def _marker_id(hass: HomeAssistant, entry: MockConfigEntry, site: str) -> str | None:
    return er.async_get(hass).async_get_entity_id("geo_location", DOMAIN, f"{DOMAIN}_loc_{entry.entry_id}_AT/DAE/{site}")


def _devices(hass: HomeAssistant, entry: MockConfigEntry) -> list[dr.DeviceEntry]:
    return dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)


async def _reconfigure(hass: HomeAssistant, entry: MockConfigEntry, *steps: dict) -> dict:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    for step in steps:
        result = await hass.config_entries.flow.async_configure(result["flow_id"], step)
    await hass.async_block_till_done()
    return result


class _Sources:
    """The reads of the flow and of the favorite coordinators, from the two sites above."""

    def __enter__(self) -> None:
        self._patches = (
            patch(
                FLOW + "async_find_station_by_evse_id",
                side_effect=lambda hass, key, evse_id: next(
                    (station for station in (MITTE, WEST) if any(p["evseId"] == evse_id for p in station["points"])), None
                ),
            ),
            patch(COORD + "async_fetch_station_by_id", side_effect=lambda hass, key, evse_id: dict(CHARGE_POINTS[evse_id])),
            patch(
                COORD + "async_fetch_station_location",
                side_effect=lambda hass, key, location_id: {k: dict(v) for k, v in SITES[location_id].items()},
            ),
        )
        for item in self._patches:
            item.start()

    def __exit__(self, *exc) -> None:
        for item in self._patches:
            item.stop()


def _by_id(evse_id: str) -> dict:
    return {CONF_API_KEY: "key", CONF_STATION_ID: evse_id}


# ----- radius overview -----------------------------------------------------------


async def test_a_new_radius_keeps_the_entities_and_the_device(hass: HomeAssistant, aioclient_mock, enable_custom_integrations) -> None:
    _serve_radius(aioclient_mock, _sites())
    entry = _entry(hass, RADIUS, unique_id="radius_47.07_15.44_5.0", options={CONF_PLUG_TYPE_SENSORS: [CCS]})
    await _setup(hass, entry)
    registry = er.async_get(hass)
    suffix = entry.entry_id[-4:].lower()
    before = _rows(hass, entry)
    # The sensor, the sensor of the chosen plug type, the number and the three selects.
    assert len(before) == 6
    free = before[f"{entry.entry_id}_free"]
    assert free == f"sensor.at_charging_stations_available_5km_{suffix}"
    assert all("_5km_" in entity_id for entity_id in before.values())
    (device,) = _devices(hass, entry)
    assert device.name == t("device_name", hass, radius=5.0)

    # What a user changes on an entity: a name, and an entity id of their own.
    registry.async_update_entity(free, name="Chargers near me")
    registry.async_update_entity(before[f"{entry.entry_id}_min_power_kw"], new_entity_id="number.my_minimum_power")
    await hass.async_block_till_done()
    before = _rows(hass, entry)
    inside, outside = _marker_id(hass, entry, "MITTE"), _marker_id(hass, entry, "FULL")
    assert inside and outside
    registry.async_update_entity(inside, name="My garage")

    # The new radius no longer holds one site and holds a new one.
    sites = [site for site in _sites() if site["stationId"] != "FULL"]
    _serve_radius(aioclient_mock, [*sites, _site("NEW", "Neu im Umkreis", 8.0, _point("E20"))])
    removed = _removed(hass)
    result = await _reconfigure(hass, entry, {**PLACE, CONF_RADIUS_KM: 10})
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "reconfigure_successful")

    assert (entry.unique_id, entry.data[CONF_RADIUS_KM]) == ("radius_47.07_15.44_10.0", 10.0)
    assert entry.options == {CONF_PLUG_TYPE_SENSORS: [CCS]}
    # The sensors, the number and the selects: the same rows under the same entity ids.
    assert _rows(hass, entry) == before
    assert before[f"{entry.entry_id}_min_power_kw"] == "number.my_minimum_power"
    assert registry.async_get(free).name == "Chargers near me"
    state = hass.states.get(free)
    assert (state.state, state.attributes["radius_km"]) == ("3", 10.0)
    assert not [s for s in hass.states.async_all() if s.attributes.get("restored")]

    # The same device, under the name of the new radius; the names of the entities follow it.
    (after,) = _devices(hass, entry)
    assert (after.id, after.identifiers) == (device.id, {(DOMAIN, entry.entry_id)})
    assert (after.name, entry.title) == (t("device_name", hass, radius=10.0), t("device_name", hass, radius=10.0))
    assert hass.states.get(before[f"{entry.entry_id}_free_ccs"]).name.startswith(t("device_name", hass, radius=10.0))

    # Markers: the site outside the new radius is gone, the one inside keeps its row.
    assert removed == [outside]
    assert registry.async_get(outside) is None
    assert _marker_id(hass, entry, "MITTE") == inside
    assert registry.async_get(inside).name == "My garage"
    assert hass.states.get(inside) is not None
    assert hass.states.get(_marker_id(hass, entry, "NEW")) is not None


async def test_a_new_centre_keeps_the_entities_and_replaces_the_markers(hass: HomeAssistant, aioclient_mock, enable_custom_integrations) -> None:
    _serve_radius(aioclient_mock, _sites())
    entry = _entry(hass, RADIUS, unique_id="radius_47.07_15.44_5.0")
    await _setup(hass, entry)
    before = _rows(hass, entry)
    (device,) = _devices(hass, entry)
    old_markers = _rows(hass, entry, markers=True)
    assert len(old_markers) == 6

    _serve_radius(aioclient_mock, [_site("ELSEWHERE", "Am anderen Ort", 2.0, _point("E30"))])
    removed = _removed(hass)
    result = await _reconfigure(hass, entry, {CONF_API_KEY: "key", CONF_LATITUDE: 48.21, CONF_LONGITUDE: 16.37, CONF_RADIUS_KM: 5})
    assert result["reason"] == "reconfigure_successful"

    assert entry.unique_id == "radius_48.21_16.37_5.0"
    assert (entry.data[CONF_LATITUDE], entry.data[CONF_LONGITUDE]) == (48.21, 16.37)
    assert str(aioclient_mock.mock_calls[-1][1]).startswith(SEARCH_URL)
    assert _rows(hass, entry) == before
    assert hass.states.get(before[f"{entry.entry_id}_free"]).state == "1"
    assert [d.id for d in _devices(hass, entry)] == [device.id]
    assert list(_rows(hass, entry, markers=True)) == [f"{DOMAIN}_loc_{entry.entry_id}_AT/DAE/ELSEWHERE"]
    assert sorted(removed) == sorted(old_markers.values())


async def test_place_and_radius_of_another_entry_are_still_refused(hass: HomeAssistant, aioclient_mock, enable_custom_integrations) -> None:
    async def _add(radius: float) -> dict:
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_MODE: MODE_RADIUS})
        return await hass.config_entries.flow.async_configure(result["flow_id"], {**PLACE, CONF_RADIUS_KM: radius})

    _serve_radius(aioclient_mock, _sites())
    first = _entry(hass, RADIUS, unique_id="radius_47.07_15.44_5.0")
    second = _entry(hass, {**RADIUS, CONF_RADIUS_KM: 10.0}, unique_id="radius_47.07_15.44_10.0")
    registry = er.async_get(hass)
    kept = registry.async_get_or_create("sensor", DOMAIN, f"{first.entry_id}_free", config_entry=first).entity_id
    with patch(SETUP, return_value=True):
        # Reconfigure cannot take the radius of the second entry at the same place.
        result = await _reconfigure(hass, first, {**PLACE, CONF_RADIUS_KM: 10})
        assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "already_configured")
        assert (first.unique_id, first.data[CONF_RADIUS_KM]) == ("radius_47.07_15.44_5.0", 5.0)
        assert registry.async_get(kept) is not None

        # After a change the entry is known under its new radius, and the old one is free again.
        result = await _reconfigure(hass, first, {**PLACE, CONF_RADIUS_KM: 20})
        assert result["reason"] == "reconfigure_successful"
        assert first.unique_id == "radius_47.07_15.44_20.0"
        assert registry.async_get(kept) is not None
        assert (await _add(20))["reason"] == "already_configured"
        assert (await _add(10))["reason"] == "already_configured"
        result = await _add(5)
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["result"].unique_id == "radius_47.07_15.44_5.0"
        assert second.unique_id == "radius_47.07_15.44_10.0"


# ----- favorites -----------------------------------------------------------------


async def test_another_favorite_charge_point_keeps_the_entities(hass: HomeAssistant, enable_custom_integrations) -> None:
    data = {CONF_ENTRY_TYPE: ENTRY_TYPE_FAVORITE, CONF_API_KEY: "key", CONF_STATION_ID: "E1", CONF_FAVORITE_NAME: None}
    with _Sources():
        entry = _entry(hass, data, unique_id="favorite_E1")
        await _setup(hass, entry)
        registry = er.async_get(hass)
        before = _rows(hass, entry)
        assert len(before) == 6
        status = before[f"{entry.entry_id}_status"]
        assert status == f"sensor.at_charging_station_favorite_parkplatz_hauptplatz_{entry.entry_id[-4:].lower()}"
        registry.async_update_entity(status, name="Charger at work")
        (device,) = _devices(hass, entry)
        removed = _removed(hass)

        result = await _reconfigure(hass, entry, _by_id("W1"), {CONF_FAVORITE_SCOPE: SCOPE_SINGLE})
        assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "reconfigure_successful")

        assert (entry.unique_id, entry.data[CONF_STATION_ID]) == ("favorite_W1", "W1")
        # The same rows: the entity ids still carry the name of the first charge point.
        assert _rows(hass, entry) == before
        assert removed == []
        assert registry.async_get(status).name == "Charger at work"
        assert hass.states.get(before[f"{entry.entry_id}_station_id"]).state == "W1"
        assert not [s for s in hass.states.async_all() if s.attributes.get("restored")]
        (after,) = _devices(hass, entry)
        assert (after.id, after.name) == (device.id, entry.title)
        assert "Raststation West" in after.name


async def test_another_favorite_site_keeps_the_site_sensors_only(hass: HomeAssistant, enable_custom_integrations) -> None:
    data = {
        CONF_ENTRY_TYPE: ENTRY_TYPE_FAVORITE_LOCATION, CONF_API_KEY: "key",
        CONF_STATION_LOCATION_ID: "AT/DAE/S77", CONF_FAVORITE_NAME: None,
    }
    with _Sources():
        entry = _entry(hass, data, unique_id="favorite_location_AT/DAE/S77")
        await _setup(hass, entry)
        registry = er.async_get(hass)
        stem = f"sensor.at_charging_station_favorite_location_parkplatz_hauptplatz_{entry.entry_id[-4:].lower()}"
        before = _rows(hass, entry)
        site_keys = ("available", "site_status", "available_ccs")
        assert before[f"{entry.entry_id}_available"] == stem
        assert before[f"{entry.entry_id}_E2_status"] == f"{stem}_connector_2_status"
        assert f"{entry.entry_id}_available_chademo" in before
        registry.async_update_entity(stem, name="Chargers at the shop")
        (device,) = _devices(hass, entry)
        removed = _removed(hass)

        result = await _reconfigure(hass, entry, _by_id("W2"), {CONF_FAVORITE_SCOPE: SCOPE_SITE})
        assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "reconfigure_successful")

        assert (entry.unique_id, entry.data[CONF_STATION_LOCATION_ID]) == ("favorite_location_AT/DAE/S88", "AT/DAE/S88")
        after = _rows(hass, entry)
        # The sensors of the site, and the count of the plug type both sites have, keep their rows.
        for key in site_keys:
            assert after[f"{entry.entry_id}_{key}"] == before[f"{entry.entry_id}_{key}"]
        assert registry.async_get(stem).name == "Chargers at the shop"
        assert (hass.states.get(stem).state, hass.states.get(stem).attributes["count_total"]) == ("2", 3)
        # The charge points of the first site and its CHAdeMO count are gone, not left as orphans.
        assert not [unique_id for unique_id in after if "_E1_" in unique_id or "_E2_" in unique_id]
        assert f"{entry.entry_id}_available_chademo" not in after
        gone = [entity_id for unique_id, entity_id in before.items() if unique_id not in after]
        assert len(gone) == 13 and sorted(removed) == sorted(gone)
        assert not [s for s in hass.states.async_all() if s.attributes.get("restored")]
        # The charge points of the new site are numbered from one.
        new_stem = f"sensor.at_charging_station_favorite_location_raststation_west_{entry.entry_id[-4:].lower()}"
        assert [after[f"{entry.entry_id}_{evse_id}_status"] for evse_id in ("W1", "W2", "W3")] == [
            f"{new_stem}_connector_{number}_status" for number in (1, 2, 3)
        ]
        assert [d.id for d in _devices(hass, entry)] == [device.id]


async def test_a_favorite_changed_between_charge_point_and_site(hass: HomeAssistant, enable_custom_integrations) -> None:
    data = {CONF_ENTRY_TYPE: ENTRY_TYPE_FAVORITE, CONF_API_KEY: "key", CONF_STATION_ID: "E1", CONF_FAVORITE_NAME: None}
    with _Sources():
        entry = _entry(hass, data, unique_id="favorite_E1")
        await _setup(hass, entry)
        before = _rows(hass, entry)
        (device,) = _devices(hass, entry)
        removed = _removed(hass)

        # Charge point -> its whole site: no sensor exists for both, so all six of the charge point go.
        result = await _reconfigure(hass, entry, _by_id("E1"), {CONF_FAVORITE_SCOPE: SCOPE_SITE})
        assert result["reason"] == "reconfigure_successful"
        assert entry.data[CONF_ENTRY_TYPE] == ENTRY_TYPE_FAVORITE_LOCATION
        site = _rows(hass, entry)
        assert not set(site) & set(before)
        assert sorted(removed) == sorted(before.values())
        assert {f"{entry.entry_id}_available", f"{entry.entry_id}_site_status", f"{entry.entry_id}_E2_status"} <= set(site)
        assert not [s for s in hass.states.async_all() if s.attributes.get("restored")]

        # And back to a single charge point: the sensors of the site are gone.
        result = await _reconfigure(hass, entry, _by_id("E2"), {CONF_FAVORITE_SCOPE: SCOPE_SINGLE})
        assert result["reason"] == "reconfigure_successful"
        assert set(_rows(hass, entry)) == set(before)
        assert not [s for s in hass.states.async_all() if s.attributes.get("restored")]
        assert [d.id for d in _devices(hass, entry)] == [device.id]
