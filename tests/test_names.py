"""Entity names, error messages and defaults that come from the translation
files: every entity keeps the entity id, the unique id and the name it had
while the names were built in Python, in all four languages; the failures
of a refresh carry a translation key; the fixed icons are in icons.json;
and the per-charge-point details few people need start disabled on a new
installation only."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ladestellen_at.const import (
    API_BASE,
    CONF_API_KEY,
    CONF_ENTRY_TYPE,
    CONF_FAVORITE_NAME,
    CONF_PLUG_TYPE_SENSORS,
    CONF_STATION_ID,
    CONF_STATION_LOCATION_ID,
    DOMAIN,
    ENTRY_TYPE_FAVORITE,
    ENTRY_TYPE_FAVORITE_LOCATION,
)

from .test_entries import OPEN, RADIUS, SITE_URL, _point
from .test_logic import STATION

LANGUAGES = ("en", "de", "fr", "it")
COMPONENT = Path(__file__).parent.parent / "custom_components" / DOMAIN

RADIUS_ID = "01JTESTENTRY0000000000RA01"
FAVORITE_ID = "01JTESTENTRY0000000000FA02"
SITE_ID = "01JTESTENTRY0000000000SI03"
E1, E2 = "AT*DAE*E0001", "AT*DAE*E0002"

# The radius device is named by the integration (unchanged), a favorite's by the entry title.
RADIUS_DEVICE = {
    "en": "Charging Stations Austria (Radius 5.0 km)",
    "de": "Ladestationen Österreich (Umkreis 5.0 km)",
    "fr": "Bornes de recharge Autriche (Rayon 5.0 km)",
    "it": "Stazioni di ricarica Austria (Raggio 5.0 km)",
}
FAVORITE_DEVICE = "Charging Station Hauptplatz"
SITE_DEVICE = "Charging Site Graz"

# unique id (without the entry id) -> entity id, and the entity's own name in en, de, fr, it:
# exactly what the integration produced before the names moved to the translation files.
RADIUS_ENTITIES = {
    "number:min_power_kw": ("number.at_charging_stations_min_power_kw_5km_ra01", (
        "Charging Stations Minimum Power", "Ladestationen Mindestleistung",
        "Bornes de recharge puissance minimale", "Stazioni di ricarica potenza minima")),
    "select:plug_type": ("select.at_charging_stations_plug_type_5km_ra01", (
        "Charging Stations Plug Type", "Ladestationen Steckertyp",
        "Bornes de recharge type de connecteur", "Stazioni di ricarica tipo di connettore")),
    "select:status": ("select.at_charging_stations_status_5km_ra01", (
        "Charging Stations Status", "Ladestationen Status", "Bornes de recharge statut", "Stazioni di ricarica stato")),
    "select:operator": ("select.at_charging_stations_operator_5km_ra01", (
        "Charging Stations Operator", "Ladestationen Betreiber",
        "Bornes de recharge exploitant", "Stazioni di ricarica gestore")),
    "sensor:free": ("sensor.at_charging_stations_available_5km_ra01", (
        "Charging Stations Free", "Ladestationen frei", "Bornes de recharge libres", "Stazioni di ricarica libere")),
    "sensor:free_ccs": ("sensor.at_charging_stations_available_5km_ra01_ccs", (
        "Charging Stations Free CCS", "Ladestationen frei CCS",
        "Bornes de recharge libres CCS", "Stazioni di ricarica libere CCS")),
}
FAVORITE_STEM = "sensor.at_charging_station_favorite_parkplatz_hauptplatz_fa02"
FAVORITE_ENTITIES = {
    "sensor:status": (FAVORITE_STEM, ("Status", "Status", "Statut", "Stato")),
    "sensor:power": (f"{FAVORITE_STEM}_power_kw", (
        "Charging Power", "Ladeleistung", "Puissance de charge", "Potenza di ricarica")),
    "sensor:price": (f"{FAVORITE_STEM}_price_ct_kwh", ("Price", "Preis", "Prix", "Prezzo")),
    "sensor:plug_type": (f"{FAVORITE_STEM}_plug_type", (
        "Plug Type", "Steckertyp", "Type de connecteur", "Tipo di connettore")),
    "sensor:operator": (f"{FAVORITE_STEM}_operator", ("Operator", "Betreiber", "Exploitant", "Gestore")),
    "sensor:station_id": (f"{FAVORITE_STEM}_station_id", ("Station ID", "Station-ID", "ID de la borne", "ID stazione")),
}
SITE_STEM = "sensor.at_charging_station_favorite_location_graz_si03"
POINT = ("Charge Point", "Ladepunkt", "Point de charge", "Punto di ricarica")
SITE_ENTITIES = {
    "sensor:available": (SITE_STEM, (
        "Available Charge Points", "Freie Ladepunkte", "Points de charge disponibles", "Punti di ricarica disponibili")),
    "sensor:available_ccs": (f"{SITE_STEM}_available_ccs", (
        "Available Charge Points CCS", "Freie Ladepunkte CCS",
        "Points de charge disponibles CCS", "Punti di ricarica disponibili CCS")),
    "sensor:available_type2": (f"{SITE_STEM}_available_type2", (
        "Available Charge Points Type 2", "Freie Ladepunkte Type 2",
        "Points de charge disponibles Type 2", "Punti di ricarica disponibili Type 2")),
    "sensor:site_status": (f"{SITE_STEM}_status", ("Status", "Status", "Statut", "Stato")),
}
for _n, _evse in ((1, E1), (2, E2)):
    for _part, _object, _names in (
        ("status", "status", ("Status", "Status", "Statut", "Stato")),
        ("power", "power_kw", ("Charging Power", "Ladeleistung", "Puissance de charge", "Potenza di ricarica")),
        ("price", "price_ct_kwh", ("Price", "Preis", "Prix", "Prezzo")),
        ("plug_type", "plug_type", ("Plug Type", "Steckertyp", "Type de connecteur", "Tipo di connettore")),
        ("operator", "operator", ("Operator", "Betreiber", "Exploitant", "Gestore")),
        ("station_id", "station_id", ("Station ID", "Station-ID", "ID de la borne", "ID stazione")),
    ):
        SITE_ENTITIES[f"sensor:{_evse}_{_part}"] = (
            f"{SITE_STEM}_connector_{_n}_{_object}",
            tuple(f"{point} {_n} {name}" for point, name in zip(POINT, _names)),
        )

# Map markers have no device; their entity id follows their name, so it depends on the language.
MARKER_WORD = ("Charging Station", "Ladestation", "Borne de recharge", "Stazione di ricarica")
MARKER_FALLBACK = ("Charging station", "Ladestation", "Borne de recharge", "Stazione di ricarica")
MARKER_OBJECT = ("charging_station", "ladestation", "borne_de_recharge", "stazione_di_ricarica")
MARKERS = {
    "AT/DAE/S77": ("150kw_parkplatz_hauptplatz", "150kW – Parkplatz Hauptplatz"),
    "AT/DAE/S78": (None, None),  # neither a name nor a town nor a power: "Charging Station – Charging station"
}

DISABLED_BY_DEFAULT = {f"sensor:{evse}_{part}" for evse in (E1, E2) for part in ("operator", "station_id")}


def _serve_all(aioclient_mock) -> None:
    station = {**STATION, "openingHours": OPEN}
    points = [_point(E1), _point(E2, "CHARGING", "STYPE2")]
    bare = {**station, "stationId": "S78", "label": None, "city": None}
    aioclient_mock.get(SITE_URL, json=station)
    aioclient_mock.get(f"{SITE_URL}/points", json=points)
    aioclient_mock.get(f"{API_BASE}/search", json=[
        {**station, "points": points}, {**bare, "points": [{**_point("AT*DAE*E0010"), "capacityKw": None}]},
    ])
    aioclient_mock.get(
        f"{API_BASE}/search/stations",
        json={"stations": [{"evseCountryId": "AT", "evseOperatorId": "DAE", "evseStationId": "S77"}]},
    )


def _entries() -> dict[str, MockConfigEntry]:
    return {
        "radius": MockConfigEntry(
            domain=DOMAIN, unique_id="radius", title="Radius", data=RADIUS, entry_id=RADIUS_ID,
            options={CONF_PLUG_TYPE_SENSORS: ["CCS"]},
        ),
        "favorite": MockConfigEntry(
            domain=DOMAIN, unique_id="favorite", title=FAVORITE_DEVICE, entry_id=FAVORITE_ID,
            data={CONF_ENTRY_TYPE: ENTRY_TYPE_FAVORITE, CONF_API_KEY: "key", CONF_STATION_ID: E1, CONF_FAVORITE_NAME: None},
        ),
        "site": _site_entry(SITE_ID, SITE_DEVICE, "Graz"),
    }


def _site_entry(entry_id: str, title: str, name: str) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN, unique_id=entry_id, title=title, entry_id=entry_id,
        data={
            CONF_ENTRY_TYPE: ENTRY_TYPE_FAVORITE_LOCATION, CONF_API_KEY: "key",
            CONF_STATION_LOCATION_ID: "AT/DAE/S77", CONF_FAVORITE_NAME: name,
        },
    )


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _setup_all(hass: HomeAssistant, aioclient_mock) -> dict[str, MockConfigEntry]:
    _serve_all(aioclient_mock)
    entries = _entries()
    for entry in entries.values():
        await _setup(hass, entry)
    return entries


def _rows(hass: HomeAssistant, entry: MockConfigEntry, *, markers: bool) -> dict[str, er.RegistryEntry]:
    rows = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    prefix = f"{entry.entry_id}_"
    return {
        f"{row.domain}:{row.unique_id.removeprefix(prefix)}": row
        for row in rows
        if (row.domain == "geo_location") is markers
    }


@pytest.mark.parametrize("language", LANGUAGES)
async def test_entity_ids_unique_ids_and_names_are_unchanged(
    hass: HomeAssistant, aioclient_mock, enable_custom_integrations, language
) -> None:
    hass.config.language = language
    index = LANGUAGES.index(language)
    entries = await _setup_all(hass, aioclient_mock)

    devices = dr.async_get(hass)
    for kind, expected, device_name in (
        ("radius", RADIUS_ENTITIES, RADIUS_DEVICE[language]),
        ("favorite", FAVORITE_ENTITIES, FAVORITE_DEVICE),
        ("site", SITE_ENTITIES, SITE_DEVICE),
    ):
        entry = entries[kind]
        (device,) = dr.async_entries_for_config_entry(devices, entry.entry_id)
        assert (device.name, device.identifiers) == (device_name, {(DOMAIN, entry.entry_id)})
        assert device.entry_type is dr.DeviceEntryType.SERVICE
        rows = _rows(hass, entry, markers=False)
        assert set(rows) == set(expected)  # the same unique ids as before, none added, none lost
        for key, (entity_id, names) in expected.items():
            row = rows[key]
            assert row.entity_id == entity_id
            assert (row.has_entity_name, row.original_name, row.device_id) == (True, names[index], device.id)
            state = hass.states.get(entity_id)
            if key in DISABLED_BY_DEFAULT and kind == "site":
                assert state is None
            else:
                # Home Assistant puts the device name in front, as it did before.
                assert state.attributes["friendly_name"] == f"{device_name} {names[index]}"

    markers = _rows(hass, entries["radius"], markers=True)
    assert set(markers) == {f"geo_location:{DOMAIN}_loc_{RADIUS_ID}_{site}" for site in MARKERS}
    for site, (object_id, label) in MARKERS.items():
        row = markers[f"geo_location:{DOMAIN}_loc_{RADIUS_ID}_{site}"]
        if label is None:
            object_id, label = MARKER_OBJECT[index], f"– {MARKER_FALLBACK[index]}"
        assert row.entity_id == f"geo_location.{MARKER_OBJECT[index]}_{object_id}"
        assert hass.states.get(row.entity_id).attributes["friendly_name"] == f"{MARKER_WORD[index]} {label}"


async def test_details_per_charge_point_start_disabled_on_a_new_installation_only(
    hass: HomeAssistant, aioclient_mock, enable_custom_integrations
) -> None:
    entries = await _setup_all(hass, aioclient_mock)
    for kind, entry in entries.items():
        for key, row in {**_rows(hass, entry, markers=False), **_rows(hass, entry, markers=True)}.items():
            disabled = kind == "site" and key in DISABLED_BY_DEFAULT
            assert (row.disabled_by is er.RegistryEntryDisabler.INTEGRATION) is disabled, key
            assert (hass.states.get(row.entity_id) is None) is disabled, key
    # What they would show is in the summary sensor all the same.
    summary = hass.states.get(SITE_STEM)
    assert summary.attributes["operator"] == "Beispiel Energie"
    assert [c["evse_id"] for c in summary.attributes["connectors"]] == [E1, E2]

    # An installation that already has these sensors keeps them: Home Assistant
    # applies the default only when it registers an entity for the first time.
    registry = er.async_get(hass)
    existing = _site_entry("01JTESTENTRY0000000000EX04", "Charging Site Alt", "Alt")
    existing.add_to_hass(hass)
    for part in ("operator", "station_id"):
        registry.async_get_or_create(
            "sensor", DOMAIN, f"{existing.entry_id}_{E1}_{part}", config_entry=existing, suggested_object_id=f"old_{part}"
        )
    assert await hass.config_entries.async_setup(existing.entry_id)
    await hass.async_block_till_done()
    assert (hass.states.get("sensor.old_operator").state, hass.states.get("sensor.old_station_id").state) == ("Beispiel Energie", E1)
    assert registry.async_get("sensor.old_operator").disabled_by is None


async def test_a_name_the_user_gave_is_kept(hass: HomeAssistant, aioclient_mock, enable_custom_integrations) -> None:
    _serve_all(aioclient_mock)
    entry = _entries()["favorite"]
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    row = registry.async_get_or_create(  # as versions before this one registered it
        "sensor", DOMAIN, f"{entry.entry_id}_power", config_entry=entry, suggested_object_id="my_charger",
        has_entity_name=False, original_name="Charging Power",
    )
    registry.async_update_entity(row.entity_id, name="My charger")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get(row.entity_id).name == "My charger"
    assert "My charger" in hass.states.get("sensor.my_charger").attributes["friendly_name"]


async def test_failed_refreshes_carry_a_translation(hass: HomeAssistant, aioclient_mock, enable_custom_integrations) -> None:
    entries = await _setup_all(hass, aioclient_mock)
    expected = {
        "radius": None,  # an empty answer is an empty area, not a failure
        "favorite": ("favorite_missing", {"station": E1}, f"Charge point {E1} no longer found in ladestellen.at data"),
        "site": ("site_missing", {"station": "AT/DAE/S77"},
                 "Site AT/DAE/S77 no longer has any charge points in ladestellen.at data"),
    }
    for kind, entry in entries.items():
        coordinator = entry.runtime_data
        aioclient_mock.clear_requests()
        for url in (f"{API_BASE}/search", f"{API_BASE}/search/stations", SITE_URL):
            aioclient_mock.get(url, exc=OSError("down"))
        await coordinator.async_refresh()
        failure = coordinator.last_exception
        assert (failure.translation_domain, failure.translation_key) == (DOMAIN, "unreachable")
        assert failure.translation_placeholders == {"error": "down"}
        assert str(failure) == "ladestellen.at unreachable: down"  # the log line stays as it was

        aioclient_mock.clear_requests()
        aioclient_mock.get(f"{API_BASE}/search", json=[])
        aioclient_mock.get(f"{API_BASE}/search/stations", json={"stations": []})
        aioclient_mock.get(SITE_URL, status=404)
        await coordinator.async_refresh()
        assert coordinator.last_update_success is (expected[kind] is None)
        if expected[kind] is not None:
            failure = coordinator.last_exception
            assert (failure.translation_key, failure.translation_placeholders, str(failure)) == expected[kind]

        aioclient_mock.clear_requests()
        for url in (f"{API_BASE}/search", f"{API_BASE}/search/stations", SITE_URL):
            aioclient_mock.get(url, status=401)
        await coordinator.async_refresh()
        failure = coordinator.last_exception
        assert (failure.translation_domain, failure.translation_key) == (DOMAIN, "auth_failed")
        assert str(failure) == "ladestellen.at rejected the API key"
    await hass.async_block_till_done()
    # Only the rejected key asks the user for a new one.
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert {flow["context"]["entry_id"] for flow in flows} == {entry.entry_id for entry in entries.values()}
    assert {flow["step_id"] for flow in flows} == {"reauth_confirm"}


@pytest.mark.parametrize("name", ["strings.json", *(f"translations/{language}.json" for language in LANGUAGES)])
def test_every_language_has_the_messages_and_names(name) -> None:
    texts = json.loads((COMPONENT / name).read_text(encoding="utf-8"))
    messages = {key: value["message"] for key, value in texts["exceptions"].items()}
    assert set(messages) == {"unreachable", "auth_failed", "favorite_missing", "site_missing"}
    assert "{error}" in messages["unreachable"]
    assert "{station}" in messages["favorite_missing"] and "{station}" in messages["site_missing"]
    names = texts["entity"]
    assert "{site}" in names["geo_location"]["site"]["name"]
    assert all("{plug}" in names["sensor"][key]["name"] for key in ("free_plug", "available_plug"))
    assert all("{n}" in value["name"] for key, value in names["sensor"].items() if key.startswith("connector_"))


# The icons that never change, as they were set in code before. The status sensors and the
# map markers are missing on purpose: their icon follows the status, and their state is a
# localized text icons.json cannot key on, so those three keep their icon in code.
FIXED_ICONS = {
    "number": {"min_power": "mdi:ev-station"},
    "select": {"plug_type": "mdi:power-plug-outline", "status": "mdi:ev-plug-ccs2", "operator": "mdi:domain"},
    "sensor": {
        "free": "mdi:ev-station",
        "free_plug": "mdi:ev-plug-ccs2",
        "power": "mdi:lightning-bolt",
        "price": "mdi:cash",
        "plug_type": "mdi:power-plug-outline",
        "operator": "mdi:domain",
        "station_id": "mdi:identifier",
        "available": "mdi:ev-station",
        "available_plug": "mdi:ev-plug-ccs2",
        "connector_power": "mdi:lightning-bolt",
        "connector_price": "mdi:cash",
        "connector_plug_type": "mdi:power-plug-outline",
        "connector_operator": "mdi:domain",
        "connector_station_id": "mdi:identifier",
    },
}
ICON_IN_CODE = {("sensor", "status"), ("sensor", "connector_status"), ("geo_location", "site")}


def test_fixed_icons_are_in_the_icon_file() -> None:
    icons = json.loads((COMPONENT / "icons.json").read_text(encoding="utf-8"))["entity"]
    assert {p: {key: value["default"] for key, value in keys.items()} for p, keys in icons.items()} == FIXED_ICONS
    # Every named entity has its icon in the file or is one of the three that follow the status.
    names = json.loads((COMPONENT / "strings.json").read_text(encoding="utf-8"))["entity"]
    named = {(platform, key) for platform, keys in names.items() for key in keys}
    assert named == {(p, key) for p, keys in FIXED_ICONS.items() for key in keys} | ICON_IN_CODE


async def test_only_the_icons_that_follow_the_status_stay_a_state_attribute(
    hass: HomeAssistant, aioclient_mock, enable_custom_integrations
) -> None:
    entries = await _setup_all(hass, aioclient_mock)
    seen = set()
    for entry in entries.values():
        for row in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
            state = hass.states.get(row.entity_id)
            if state is None:  # disabled by default
                continue
            seen.add((row.domain, row.translation_key))
            if (row.domain, row.translation_key) in ICON_IN_CODE:
                assert state.attributes["icon"].startswith("mdi:"), row.entity_id
            else:
                assert "icon" not in state.attributes, row.entity_id
                assert row.translation_key in FIXED_ICONS[row.domain], row.entity_id
    assert ICON_IN_CODE <= seen
    assert hass.states.get(FAVORITE_STEM).attributes["icon"] == "mdi:ev-station"  # available
    assert hass.states.get(f"{SITE_STEM}_connector_2_status").attributes["icon"] == "mdi:car-electric"  # occupied
