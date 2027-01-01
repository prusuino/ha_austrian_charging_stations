"""Complete entries, from setup to unload: a radius overview with its
filters, map markers and per-plug sensors, a favorite charge point and a
favorite site whose charge points come and go. The answers of ladestellen.at
are the station of test_logic in variations."""
from __future__ import annotations

from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import HomeAssistant, State
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ladestellen_at.const import (
    API_BASE,
    CONF_API_KEY,
    CONF_ENTRY_TYPE,
    CONF_FAVORITE_NAME,
    CONF_MIN_POWER_KW,
    CONF_OPERATOR,
    CONF_PLUG_TYPE,
    CONF_PLUG_TYPE_SENSORS,
    CONF_STATION_ID,
    CONF_STATUS,
    DOMAIN,
    ENTRY_TYPE_FAVORITE,
    FILTER_ALL,
    STATUS_AVAILABLE,
    STATUS_OCCUPIED,
)
from custom_components.ladestellen_at.localization import localized_site_status, localized_status, t

from .test_entries import OPEN, RADIUS, SITE, SITE_URL, _entry, _point, _refresh, _serve, _setup
from .test_logic import STATION

SEARCH_URL = f"{API_BASE}/search"
CCS, TYPE2, CHADEMO = "CCS", "Type 2", "CHAdeMO"
FAVORITE = {CONF_ENTRY_TYPE: ENTRY_TYPE_FAVORITE, CONF_API_KEY: "key", CONF_STATION_ID: "E1", CONF_FAVORITE_NAME: None}


def _site(station_id: str, label: str | None, distance: float, *points: dict, **changes) -> dict:
    return {
        **STATION, "stationId": station_id, "label": label, "distance": distance,
        "openingHours": OPEN, "points": list(points), **changes,
    }


def _sites() -> list[dict]:
    return [
        _site("MITTE", "Parkplatz Hauptplatz", 1.0, _point("E1"), _point("E2", "CHARGING")),
        _site("FULL", "Bahnhof", 0.5, _point("E3", "BLOCKED")),
        _site("SHOP", "Einkaufszentrum", 3.0, _point("E4", "OUTOFORDER"), openingHours=STATION["openingHours"]),
        _site("BROKEN", "Defekt", 4.0, _point("E5", "OUTOFORDER"), _point("E6", "INOPERATIVE")),
        _site("SLOW", "Siedlung", 2.0, {**_point("E7", plug="STYPE2"), "capacityKw": 22}, operatorName="Andere Energie"),
        _site("ODD", None, 4.5, _point("E8", None, "CG105"), operatorName=None, operatorId=None),
    ]


def _serve_radius(aioclient_mock, sites: list) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.get(SEARCH_URL, json=sites)


def _fail(aioclient_mock) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.get(SEARCH_URL, status=503)


def _entity_id(hass: HomeAssistant, domain: str, entry: MockConfigEntry, part: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{part}")
    assert entity_id is not None, f"no {domain} for {part}"
    return entity_id


def _state(hass: HomeAssistant, domain: str, entry: MockConfigEntry, part: str) -> State | None:
    return hass.states.get(_entity_id(hass, domain, entry, part))


def _marker(hass: HomeAssistant, entry: MockConfigEntry, site: str) -> State | None:
    unique_id = f"{DOMAIN}_loc_{entry.entry_id}_AT/{'' if site == 'ODD' else 'DAE'}/{site}"
    entity_id = er.async_get(hass).async_get_entity_id("geo_location", DOMAIN, unique_id)
    return hass.states.get(entity_id) if entity_id else None


# ----- radius overview -----------------------------------------------------------


async def test_radius_entry_with_its_filters(hass: HomeAssistant, aioclient_mock, enable_custom_integrations) -> None:
    _serve_radius(aioclient_mock, _sites())
    entry = _entry(hass, RADIUS)
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert _state(hass, "sensor", entry, "free").state == "2"

    # minimum power, as a number entity
    number = _entity_id(hass, "number", entry, "min_power_kw")
    assert hass.states.get(number).state == "0.0"
    await hass.services.async_call("number", "set_value", {"entity_id": number, "value": 50}, blocking=True)
    await _refresh(hass, entry)
    assert entry.options[CONF_MIN_POWER_KW] == 50.0
    assert hass.states.get(number).state == "50.0"
    assert _state(hass, "sensor", entry, "free").state == "1"  # the 22 kW site is out
    await hass.services.async_call("number", "set_value", {"entity_id": number, "value": 0}, blocking=True)

    async def choose(select: str, option: str) -> str:
        await hass.services.async_call("select", "select_option", {"entity_id": select, "option": option}, blocking=True)
        await _refresh(hass, entry)
        assert hass.states.get(select).state == option
        return _state(hass, "sensor", entry, "free").state

    # plug type
    plug = _entity_id(hass, "select", entry, "plug_type")
    everything = t("option_all", hass)
    assert hass.states.get(plug).state == everything
    assert hass.states.get(plug).attributes["options"] == [everything, CCS, CHADEMO, TYPE2]
    assert await choose(plug, TYPE2) == "1"
    assert entry.options[CONF_PLUG_TYPE] == TYPE2
    assert await choose(plug, everything) == "2"
    assert entry.options[CONF_PLUG_TYPE] == FILTER_ALL

    # status
    status = _entity_id(hass, "select", entry, "status")
    _, only_free, only_occupied = hass.states.get(status).attributes["options"]
    for option, stored, count in ((only_free, STATUS_AVAILABLE, 2), (only_occupied, STATUS_OCCUPIED, 2), (everything, FILTER_ALL, 8)):
        await choose(status, option)
        assert entry.options[CONF_STATUS] == stored
        assert _state(hass, "sensor", entry, "free").attributes["total_after_filter"] == count

    # operator
    operator = _entity_id(hass, "select", entry, "operator")
    assert hass.states.get(operator).attributes["options"] == [everything, "Andere Energie", "Beispiel Energie"]
    assert await choose(operator, "Andere Energie") == "1"
    assert entry.options[CONF_OPERATOR] == "Andere Energie"
    assert await choose(operator, everything) == "2"
    assert entry.options[CONF_OPERATOR] == FILTER_ALL


async def test_map_markers_one_per_site(hass: HomeAssistant, aioclient_mock, enable_custom_integrations, freezer) -> None:
    freezer.move_to("2026-11-09T12:00:00+01:00")  # a Monday at noon: the shop is open
    sites = _sites()
    _serve_radius(aioclient_mock, sites)
    entry = _entry(hass, RADIUS)
    await _setup(hass, entry)
    registry = er.async_get(hass)
    markers = [e for e in er.async_entries_for_config_entry(registry, entry.entry_id) if e.domain == "geo_location"]
    assert len(markers) == 6  # eight charge points at six sites
    assert all(e.hidden_by is er.RegistryEntryHider.INTEGRATION for e in markers)

    mitte = _marker(hass, entry, "MITTE")  # one of two free
    assert (mitte.state, mitte.attributes["status"]) == ("1.0", t("map_label_free", hass, free=1, total=2))
    assert (mitte.attributes["max_power_kw"], mitte.attributes["plug_types"]) == (150, [CCS])
    assert mitte.attributes["icon"] == "mdi:ev-station"
    full = _marker(hass, entry, "FULL")  # a single occupied charge point
    assert (full.attributes["status"], full.attributes["icon"]) == (localized_status("Occupied", hass), "mdi:car-electric")
    shop = _marker(hass, entry, "SHOP")  # out of service during its opening hours: not "closed"
    assert (shop.attributes["status"], shop.attributes["icon"]) == (localized_status("OutOfService", hass), "mdi:alert-circle-outline")
    broken = _marker(hass, entry, "BROKEN")  # everything out of service at a 24 h site
    assert broken.attributes["status"] == localized_site_status("out_of_service", hass)
    odd = _marker(hass, entry, "ODD")  # no status, no operator, no name: the town stands in
    assert (odd.attributes["icon"], odd.attributes["operator"]) == ("mdi:help-circle-outline", t("unknown_operator", hass))
    assert "Graz" in odd.attributes["friendly_name"]

    # A charge point becomes free: the label follows without a new entity.
    sites[0]["points"][1]["status"] = "AVAILABLE"
    _serve_radius(aioclient_mock, sites)
    await _refresh(hass, entry)
    assert _marker(hass, entry, "MITTE").attributes["status"] == t("map_label_free", hass, free=2, total=2)

    # The source fails: the markers go unavailable, like the sensors.
    _fail(aioclient_mock)
    await _refresh(hass, entry)
    assert _marker(hass, entry, "MITTE").state == "unavailable"
    assert _state(hass, "sensor", entry, "free").state == "unavailable"
    _serve_radius(aioclient_mock, sites)
    await _refresh(hass, entry)
    assert _marker(hass, entry, "MITTE").state == "1.0"

    # A site that no longer passes the filters loses its marker, not its registry row.
    slow = _marker(hass, entry, "SLOW").entity_id
    hass.config_entries.async_update_entry(entry, options={CONF_MIN_POWER_KW: 50})
    await _refresh(hass, entry)
    assert hass.states.get(slow) is None
    assert registry.async_get(slow) is not None
    assert _marker(hass, entry, "MITTE") is not None


async def test_only_the_nearest_sites_get_a_marker(hass: HomeAssistant, aioclient_mock, enable_custom_integrations) -> None:
    _serve_radius(aioclient_mock, _sites())
    entry = _entry(hass, RADIUS)
    with patch("custom_components.ladestellen_at.geo_location.MAX_MAP_MARKERS", 2):
        await _setup(hass, entry)
    assert len(hass.states.async_all("geo_location")) == 2
    assert _marker(hass, entry, "FULL") is not None and _marker(hass, entry, "MITTE") is not None  # 0.5 and 1 km
    assert _state(hass, "sensor", entry, "free").state == "2"  # the count covers every site


async def test_the_search_answer_is_cut_to_what_can_be_used(
    hass: HomeAssistant, aioclient_mock, enable_custom_integrations, caplog
) -> None:
    _serve_radius(aioclient_mock, [
        _site("MITTE", "Parkplatz Hauptplatz", 1.0, _point("E1"), "broken", {"status": "AVAILABLE"}),
        _site("GONE", "Abgebaut", 1.0, _point("E2"), stationStatus="INACTIVE"),
        _site("FAR", "Weit weg", 5.1, _point("E3")),  # outside the radius of 5 km
    ])
    entry = _entry(hass, RADIUS)
    await _setup(hass, entry)
    assert list(entry.runtime_data.data["all_stations"]) == ["E1"]
    assert "ERROR" not in caplog.text


async def test_markers_of_older_versions_are_migrated(hass: HomeAssistant, aioclient_mock, enable_custom_integrations) -> None:
    entry = _entry(hass, RADIUS)
    registry = er.async_get(hass)
    scoped = f"{DOMAIN}_loc_{entry.entry_id}_AT/DAE/"

    def before(domain: str, unique_id: str, name: str) -> er.RegistryEntry:
        return registry.async_get_or_create(domain, DOMAIN, unique_id, config_entry=entry, suggested_object_id=name)

    per_connector = before("geo_location", "E1", "old_connector")
    unscoped = before("geo_location", f"{DOMAIN}_loc_AT/DAE/MITTE", "mitte_kept")
    before("geo_location", f"{scoped}SLOW", "slow_new")
    duplicate = before("geo_location", f"{DOMAIN}_loc_AT/DAE/SLOW", "slow_old")
    before("sensor", f"{entry.entry_id}_free", "kept_sensor")
    _serve_radius(aioclient_mock, _sites())
    await _setup(hass, entry)
    assert registry.async_get(per_connector.entity_id) is None  # one marker per connector: gone
    assert registry.async_get(duplicate.entity_id) is None  # its migrated twin exists already
    assert registry.async_get(unscoped.entity_id).unique_id == f"{scoped}MITTE"  # same entity id, new unique id
    assert hass.states.get("geo_location.mitte_kept") is not None
    assert hass.states.get("geo_location.slow_new") is not None
    assert hass.states.get("sensor.kept_sensor").state == "2"


async def test_plug_type_sensors_follow_the_configure_dialog(
    hass: HomeAssistant, aioclient_mock, enable_custom_integrations
) -> None:
    _serve_radius(aioclient_mock, _sites())
    entry = _entry(hass, RADIUS, options={CONF_MIN_POWER_KW: 50.0, CONF_PLUG_TYPE: CHADEMO})
    await _setup(hass, entry)
    registry = er.async_get(hass)
    assert registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_free_ccs") is None

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "init")
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_PLUG_TYPE_SENSORS: [CCS, "Tesla"]})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    # The live filters stored by the number and select entities survive the dialog.
    assert entry.options == {CONF_MIN_POWER_KW: 50.0, CONF_PLUG_TYPE: CHADEMO, CONF_PLUG_TYPE_SENSORS: [CCS, "Tesla"]}
    # The plug-type filter of the map (CHAdeMO) does not count here.
    ccs = _state(hass, "sensor", entry, "free_ccs")
    assert (ccs.state, ccs.attributes["plug_type"]) == ("1", CCS)
    assert _state(hass, "sensor", entry, "free_tesla").state == "0"  # a plug type no site here has

    # Deselected again: the sensor and its registry row go.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(result["flow_id"], {CONF_PLUG_TYPE_SENSORS: ["Tesla"]})
    await hass.async_block_till_done()
    assert registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_free_ccs") is None
    assert hass.states.get(ccs.entity_id) is None
    assert _state(hass, "sensor", entry, "free_tesla") is not None


async def test_radius_entry_survives_a_card_that_cannot_be_served_and_unloads(
    hass: HomeAssistant, aioclient_mock, enable_custom_integrations
) -> None:
    _serve_radius(aioclient_mock, _sites())
    entry = _entry(hass, RADIUS)
    with patch("custom_components.ladestellen_at.async_serve_card", side_effect=RuntimeError("no http")):
        await _setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED

    _fail(aioclient_mock)
    for _ in range(3):
        await _refresh(hass, entry)
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, f"unreachable_{entry.entry_id}") is not None
    ir.async_create_issue(
        hass, "other_domain", f"unreachable_{entry.entry_id}", is_fixable=False,
        severity=ir.IssueSeverity.WARNING, translation_key="unreachable",
    )
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert issues.async_get_issue(DOMAIN, f"unreachable_{entry.entry_id}") is None
    assert issues.async_get_issue("other_domain", f"unreachable_{entry.entry_id}") is not None


async def test_setup_is_retried_while_the_source_is_down_but_not_with_a_rejected_key(
    hass: HomeAssistant, aioclient_mock, enable_custom_integrations
) -> None:
    _fail(aioclient_mock)
    entry = _entry(hass, RADIUS)
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY

    aioclient_mock.clear_requests()
    aioclient_mock.get(SEARCH_URL, status=403)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    (flow,) = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert flow["step_id"] == "reauth_confirm"


# ----- favorite charge point -----------------------------------------------------


async def test_favorite_charge_point(hass: HomeAssistant, aioclient_mock, enable_custom_integrations) -> None:
    def serve(point: dict, hours: list | None) -> None:
        aioclient_mock.clear_requests()
        aioclient_mock.get(
            f"{SEARCH_URL}/stations",
            json={"stations": [{"evseCountryId": "AT", "evseOperatorId": "DAE", "evseStationId": "S77"}]},
        )
        aioclient_mock.get(SITE_URL, json={**STATION, "openingHours": hours})
        aioclient_mock.get(f"{SITE_URL}/points", json=[point, _point("E2", "CHARGING")])

    serve({**_point("E1"), "priceCentKwh": 49}, STATION["openingHours"])
    entry = _entry(hass, FAVORITE)
    await _setup(hass, entry)
    status = _state(hass, "sensor", entry, "status")
    assert "parkplatz_hauptplatz" in status.entity_id  # named after the station
    assert (status.state, status.attributes["status_raw"], status.attributes["at_status"]) == ("Available", "Available", "AVAILABLE")
    # Monday to Friday share their hours and are shown as one range; Sunday is closed and left out.
    assert status.attributes["opening_hours"] == "Mon–Fri 06:00–22:00 · Sat 08:00–18:00"
    assert status.attributes["opening_hours_text"] == status.attributes["opening_hours"]
    assert [_state(hass, "sensor", entry, part).state for part in ("power", "price", "plug_type", "operator", "station_id")] == [
        "150", "49", CCS, "Beispiel Energie", "E1",
    ]

    serve({**_point("E1", "RESERVED"), "freeOfCharge": True}, OPEN)
    await _refresh(hass, entry)
    status = _state(hass, "sensor", entry, "status")
    assert (status.attributes["status_raw"], status.attributes["at_status"]) == ("Occupied", "RESERVED")
    assert status.attributes["opening_hours"] == t("opening_24h", hass)
    assert _state(hass, "sensor", entry, "price").state == "0"  # explicitly free of charge

    serve(_point("E1"), None)  # neither hours nor a price published
    await _refresh(hass, entry)
    attributes = _state(hass, "sensor", entry, "status").attributes
    assert (attributes["opening_hours"], attributes["opening_hours_text"]) == (None, t("opening_unknown", hass))
    assert _state(hass, "sensor", entry, "price").state == "unknown"

    # The charge point is gone while its station stays: a repair notice at once, which goes with its return.
    serve(_point("E9"), OPEN)
    await _refresh(hass, entry)
    issues = ir.async_get(hass)
    assert _state(hass, "sensor", entry, "status").state == "unavailable"
    assert issues.async_get_issue(DOMAIN, f"favorite_missing_{entry.entry_id}") is not None
    serve(_point("E1"), OPEN)
    await _refresh(hass, entry)
    assert not issues.issues

    # The search names no station the charge point could be read from.
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{SEARCH_URL}/stations", json={"stations": [{"evseCountryId": "AT"}]})
    await _refresh(hass, entry)
    assert issues.async_get_issue(DOMAIN, f"favorite_missing_{entry.entry_id}") is not None

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "no_options")


# ----- favorite site -------------------------------------------------------------


async def test_favorite_site_follows_its_charge_points(hass: HomeAssistant, aioclient_mock, enable_custom_integrations) -> None:
    entry = _entry(hass, SITE)
    _serve(aioclient_mock, {**_point("E1"), "priceCentKwh": 49}, {**_point("E2", "CHARGING"), "freeOfCharge": True})
    await _setup(hass, entry)
    summary = _state(hass, "sensor", entry, "available")
    assert (summary.state, summary.attributes["count_total"], summary.attributes["site_status"]) == ("1", 2, "available")
    assert summary.attributes["available_by_plug_type"] == {CCS: 1}
    assert [(c["evse_id"], c["status_raw"], c["price_cent_kwh"]) for c in summary.attributes["connectors"]] == [
        ("E1", "Available", 49), ("E2", "Occupied", None),
    ]
    assert [_state(hass, "sensor", entry, f"{evse}_price").state for evse in ("E1", "E2")] == ["49", "0"]
    assert _state(hass, "sensor", entry, "available_ccs").state == "1"

    # A CHAdeMO charge point is added, the second CCS one is taken away.
    second = _entity_id(hass, "sensor", entry, "E2_status")
    _serve(aioclient_mock, _point("E1"), _point("E3", plug="CHADEMO"))
    await _refresh(hass, entry)
    assert hass.states.get(second) is None  # E2's sensors are gone
    assert er.async_get(hass).async_get(second) is not None  # its registry row is kept
    assert _state(hass, "sensor", entry, "available_chademo").state == "1"
    assert _state(hass, "sensor", entry, "available").state == "2"

    # It goes again: no CHAdeMO count without a CHAdeMO plug.
    _serve(aioclient_mock, _point("E1"))
    await _refresh(hass, entry)
    assert _state(hass, "sensor", entry, "available_chademo") is None

    # The whole site has no charge points any more.
    _serve(aioclient_mock)
    await _refresh(hass, entry)
    assert _state(hass, "sensor", entry, "available").state == "unavailable"
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"favorite_missing_{entry.entry_id}") is not None

    entry.runtime_data.async_set_updated_data({})  # nothing known at all
    await hass.async_block_till_done()
    summary = _state(hass, "sensor", entry, "available")
    assert summary.state == "0" and "connectors" not in summary.attributes


# ----- closed or out of service on the map --------------------------------------


async def test_marker_says_closed_only_outside_known_opening_hours(
    hass: HomeAssistant, aioclient_mock, enable_custom_integrations, freezer
) -> None:
    freezer.move_to("2026-11-08T12:00:00+01:00")  # a Sunday: the shop of _sites is closed
    sites = [
        *_sites(),
        _site("NOHOURS", "Ohne Zeiten", 2.5, _point("E9", "OUTOFORDER"), openingHours=None),
        _site("NOHOURS2", "Ohne Zeiten, zwei", 2.6, _point("E10", "OUTOFORDER"), _point("E11", "OUTOFORDER"), openingHours=[]),
        _site("SHOP2", "Zwei im Laden", 3.5, _point("E12", "OUTOFORDER"), _point("E13"), openingHours=STATION["openingHours"]),
    ]
    _serve_radius(aioclient_mock, sites)
    entry = _entry(hass, RADIUS)
    await _setup(hass, entry)
    assert _marker(hass, entry, "SHOP").attributes["status"] == localized_site_status("closed", hass)
    assert _marker(hass, entry, "SHOP2").attributes["status"] == localized_site_status("closed", hass)
    assert _marker(hass, entry, "NOHOURS").attributes["status"] == localized_status("OutOfService", hass)
    assert _marker(hass, entry, "NOHOURS2").attributes["status"] == localized_site_status("out_of_service", hass)
    assert _marker(hass, entry, "BROKEN").attributes["status"] == localized_site_status("out_of_service", hass)


# ----- markers of sites that are gone -------------------------------------------


def _marker_row(registry: er.EntityRegistry, entry: MockConfigEntry, site: str, name: str) -> str:
    return registry.async_get_or_create(
        "geo_location", DOMAIN, f"{DOMAIN}_loc_{entry.entry_id}_AT/DAE/{site}", config_entry=entry, suggested_object_id=name
    ).entity_id


async def test_markers_of_sites_that_left_the_registry_are_removed_at_setup(
    hass: HomeAssistant, aioclient_mock, enable_custom_integrations
) -> None:
    _serve_radius(aioclient_mock, _sites())
    entry = _entry(hass, RADIUS, options={CONF_MIN_POWER_KW: 50})
    other = _entry(hass, RADIUS, disabled_by=ConfigEntryDisabler.USER)
    registry = er.async_get(hass)
    gone = _marker_row(registry, entry, "GONE", "gone")
    filtered_out = _marker_row(registry, entry, "SLOW", "slow")  # still in the radius, hidden by the power filter
    shown = _marker_row(registry, entry, "MITTE", "mitte")
    foreign = _marker_row(registry, other, "GONE", "gone_elsewhere")
    sensor = registry.async_get_or_create("sensor", DOMAIN, f"{entry.entry_id}_free_gone", config_entry=entry).entity_id
    await _setup(hass, entry)
    assert registry.async_get(gone) is None
    assert hass.states.get(gone) is None
    assert registry.async_get(filtered_out) is not None
    assert hass.states.get(shown).state == "1.0"
    assert registry.async_get(foreign) is not None  # another entry's marker
    assert registry.async_get(sensor) is not None  # not a marker


async def test_markers_stay_when_the_first_answer_is_empty(hass: HomeAssistant, aioclient_mock, enable_custom_integrations) -> None:
    _serve_radius(aioclient_mock, [])
    entry = _entry(hass, RADIUS)
    registry = er.async_get(hass)
    kept = _marker_row(registry, entry, "MITTE", "mitte")
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert registry.async_get(kept) is not None
