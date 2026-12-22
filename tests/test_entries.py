"""Complete entries on a faked registry: a favorite site whose charge points
come and go, charge points without a status, and a station that is gone."""
from __future__ import annotations

import gc

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ladestellen_at.const import (
    API_BASE,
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
    ENTRY_TYPE_RADIUS,
)
from custom_components.ladestellen_at.coordinator import plug_family
from custom_components.ladestellen_at.localization import localized_status, t

from .test_logic import STATION

SITE_URL = f"{API_BASE}/countries/AT/operators/DAE/stations/S77"
SITE = {
    CONF_ENTRY_TYPE: ENTRY_TYPE_FAVORITE_LOCATION, CONF_API_KEY: "key",
    CONF_STATION_LOCATION_ID: "AT/DAE/S77", CONF_FAVORITE_NAME: "Graz",
}
RADIUS = {
    CONF_ENTRY_TYPE: ENTRY_TYPE_RADIUS, CONF_API_KEY: "key",
    CONF_LATITUDE: 47.07, CONF_LONGITUDE: 15.44, CONF_RADIUS_KM: 5.0,
}
OPEN = [{"fromWeekday": "MONDAY", "fromTime": "00:00", "toWeekday": "SUNDAY", "toTime": "24:00"}]


def _point(evse_id: str, status: str | None = "AVAILABLE", plug: str = "CCCS2") -> dict:
    return {"evseId": evse_id, "status": status, "connectorType": [plug], "capacityKw": 150}


def _serve(aioclient_mock, *points: dict) -> None:
    station = {**STATION, "openingHours": OPEN}
    aioclient_mock.clear_requests()
    aioclient_mock.get(SITE_URL, json=station)
    aioclient_mock.get(f"{SITE_URL}/points", json=list(points))
    aioclient_mock.get(f"{API_BASE}/search", json=[{**station, "points": list(points)}])


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _refresh(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


def _entry(hass: HomeAssistant, data: dict, **kwargs) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, title="Test", data=data, **kwargs)
    entry.add_to_hass(hass)
    return entry


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, part: str) -> str | None:
    return er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{part}")


def _tiles(hass: HomeAssistant, entry: MockConfigEntry) -> dict[str, int]:
    connectors = hass.states.get(_entity_id(hass, entry, "available")).attributes["connectors"]
    return {c["evse_id"]: c["number"] for c in connectors}


async def test_a_charge_point_that_joins_gets_a_number_of_its_own(
    hass: HomeAssistant, aioclient_mock, enable_custom_integrations
) -> None:
    entry = _entry(hass, SITE)
    _serve(aioclient_mock, _point("A"), _point("C"))
    await _setup(hass, entry)
    assert _entity_id(hass, entry, "C_status").endswith("_connector_2_status")

    _serve(aioclient_mock, _point("A"), _point("B"), _point("C"))
    await _refresh(hass, entry)
    assert _entity_id(hass, entry, "B_status").endswith("_connector_3_status")
    assert _tiles(hass, entry) == {"A": 1, "B": 3, "C": 2}

    # A leaves, Home Assistant restarts, D joins: nobody takes the number of A.
    _serve(aioclient_mock, _point("B"), _point("C"), _point("D"))
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert _tiles(hass, entry) == {"B": 3, "C": 2, "D": 4}
    for evse_id, number in {"A": 1, "B": 3, "C": 2, "D": 4}.items():
        assert _entity_id(hass, entry, f"{evse_id}_status").endswith(f"_connector_{number}_status")


async def test_only_the_charge_point_with_a_double_number_gets_another(
    hass: HomeAssistant, aioclient_mock, enable_custom_integrations
) -> None:
    """What earlier versions registered: B joined A and C as a second number 2."""
    entry = _entry(hass, SITE)
    before = {"A": "x_connector_1_status", "C": "x_connector_2_status", "B": "x_connector_2_status_2"}
    for evse_id, object_id in before.items():
        er.async_get(hass).async_get_or_create(
            "sensor", DOMAIN, f"{entry.entry_id}_{evse_id}_status", config_entry=entry, suggested_object_id=object_id
        )
    _serve(aioclient_mock, _point("A"), _point("B"), _point("C"))
    await _setup(hass, entry)
    for evse_id, object_id in before.items():
        assert _entity_id(hass, entry, f"{evse_id}_status") == f"sensor.{object_id}"
    assert _tiles(hass, entry) == {"A": 1, "B": 3, "C": 2}


async def test_disabled_sensors_of_a_charge_point_that_leaves(
    hass: HomeAssistant, aioclient_mock, enable_custom_integrations, caplog
) -> None:
    entry = _entry(hass, SITE)
    for part in ("B_power", "available_chademo"):
        er.async_get(hass).async_get_or_create(
            "sensor", DOMAIN, f"{entry.entry_id}_{part}", config_entry=entry, disabled_by=er.RegistryEntryDisabler.USER
        )
    _serve(aioclient_mock, _point("A"), _point("B", plug="GCHADEMO"))
    await _setup(hass, entry)
    assert hass.states.get(_entity_id(hass, entry, "B_status")) is not None
    _serve(aioclient_mock, _point("A"))
    await _refresh(hass, entry)
    gc.collect()  # a failed task is reported when it is thrown away
    await hass.async_block_till_done()
    assert hass.states.get(_entity_id(hass, entry, "B_status")) is None
    assert "exception was never retrieved" not in caplog.text


async def test_a_disabled_plug_type_sensor_can_be_deselected(
    hass: HomeAssistant, aioclient_mock, enable_custom_integrations
) -> None:
    ccs = plug_family("CCCS2")
    entry = _entry(hass, RADIUS, options={CONF_PLUG_TYPE_SENSORS: [ccs]})
    er.async_get(hass).async_get_or_create(
        "sensor", DOMAIN, f"{entry.entry_id}_free_ccs", config_entry=entry, disabled_by=er.RegistryEntryDisabler.USER
    )
    _serve(aioclient_mock, _point("A"))
    await _setup(hass, entry)
    hass.config_entries.async_update_entry(entry, options={CONF_PLUG_TYPE_SENSORS: []})
    await hass.async_block_till_done()
    assert _entity_id(hass, entry, "free_ccs") is None


async def test_charge_points_without_a_status_are_unknown_not_occupied(
    hass: HomeAssistant, aioclient_mock, enable_custom_integrations
) -> None:
    _serve(aioclient_mock, _point("A", None), _point("B", None))
    site, radius = _entry(hass, SITE), _entry(hass, RADIUS)
    await _setup(hass, site)
    if radius.state.name == "NOT_LOADED":
        await _setup(hass, radius)

    def marker():
        return hass.states.async_all("geo_location")[0]

    assert marker().attributes["status"] == localized_status("Unknown", hass)
    assert (marker().attributes["count_unknown"], marker().attributes["count_total"]) == (2, 2)
    assert hass.states.get(_entity_id(hass, radius, "free")).attributes["unknown_after_filter"] == 2
    assert hass.states.get(_entity_id(hass, site, "available")).attributes["count_unknown"] == 2

    _serve(aioclient_mock, _point("A", None), _point("B", "CHARGING"))
    await _refresh(hass, radius)
    assert marker().attributes["status"] == t("map_label_free", hass, free=0, total=2)


async def test_a_station_the_registry_no_longer_knows_is_reported_as_gone(
    hass: HomeAssistant, aioclient_mock, enable_custom_integrations
) -> None:
    issues = ir.async_get(hass)
    site = _entry(hass, SITE)
    _serve(aioclient_mock, _point("A"))
    await _setup(hass, site)

    aioclient_mock.clear_requests()
    aioclient_mock.get(SITE_URL, status=404)
    await _refresh(hass, site)
    assert issues.async_get_issue(DOMAIN, f"favorite_missing_{site.entry_id}") is not None

    # Any other failure is the service, not the station.
    _serve(aioclient_mock, _point("A"))
    await _refresh(hass, site)
    assert not issues.issues
    aioclient_mock.clear_requests()
    aioclient_mock.get(SITE_URL, status=503)
    for _ in range(3):
        await _refresh(hass, site)
    assert {issue_id for _, issue_id in issues.issues} == {f"unreachable_{site.entry_id}"}


async def test_a_charge_point_whose_station_is_gone(hass: HomeAssistant, aioclient_mock, enable_custom_integrations) -> None:
    aioclient_mock.get(
        f"{API_BASE}/search/stations",
        json={"stations": [{"evseCountryId": "AT", "evseOperatorId": "DAE", "evseStationId": "S77"}]},
    )
    aioclient_mock.get(SITE_URL, status=404)
    entry = _entry(hass, {CONF_ENTRY_TYPE: ENTRY_TYPE_FAVORITE, CONF_API_KEY: "key", CONF_STATION_ID: "A"})
    await _setup(hass, entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"favorite_missing_{entry.entry_id}") is not None
