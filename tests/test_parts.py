"""Smaller parts: the site id of a favorite, opening hours in odd shapes, the
labels of the picker, the diagnostics download, the conditions, and the
behavior on a Home Assistant too old for triggers and conditions."""
from __future__ import annotations

import importlib
import json
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.ladestellen_at import condition, trigger
from custom_components.ladestellen_at.const import CONF_API_KEY, DOMAIN
from custom_components.ladestellen_at.coordinator import (
    _convert_opening_hours,
    _parse_point,
    async_fetch_station_location,
    group_by_location,
    icon_for_status,
    is_closed_all_day_today,
    is_open_now,
    weekly_opening_periods,
)
from custom_components.ladestellen_at.diagnostics import (
    MAX_ITEMS,
    MAX_TEXT,
    REDACTED,
    _compact,
    _coordinator_info,
    async_get_config_entry_diagnostics,
)
from custom_components.ladestellen_at.localization import location_display_label, station_display_label

from .test_entries import RADIUS, _entry, _point, _serve, _setup
from .test_logic import STATION

VIENNA = ZoneInfo("Europe/Vienna")
MONDAY_NOON = datetime(2026, 11, 23, 12, 0, tzinfo=VIENNA)
MONDAY_NIGHT = datetime(2026, 11, 23, 23, 30, tzinfo=VIENNA)


async def test_a_site_id_that_is_none_finds_nothing(hass: HomeAssistant, aioclient_mock) -> None:
    assert await async_fetch_station_location(hass, "key", "S77") == {}
    assert aioclient_mock.call_count == 0


def test_the_position_of_the_station_stands_in_for_a_charge_point_without_one() -> None:
    flat = {**STATION, "location": "unknown", "latitude": 47.0, "longitude": 15.0}
    parsed = _parse_point(flat, _point("E1"))
    assert (parsed["latitude"], parsed["longitude"]) == (47.0, 15.0)


# ----- opening hours -------------------------------------------------------------


def test_opening_hour_entries_that_cannot_be_read_are_skipped() -> None:
    good = {"fromWeekday": "MONDAY", "fromTime": "08:00", "toWeekday": "MONDAY", "toTime": "20:00"}
    assert _convert_opening_hours([{**good, "fromWeekday": "HOLIDAY"}, {**good, "toTime": None}, "broken", good]) == (
        False, [{"on": "Monday", "Period": [{"begin": "08:00", "end": "20:00"}]}],
    )


def test_opening_hours_in_odd_shapes() -> None:
    night = [{"on": "Monday", "Period": ["no period", {"begin": "soon", "end": "20:00"}, {"begin": "22:00", "end": "06:00"}]}]
    assert is_open_now(night, MONDAY_NIGHT) is True  # a period over midnight
    assert is_open_now(night, MONDAY_NOON) is False
    assert is_open_now(["no entry", {"on": "Tuesday", "Period": []}], MONDAY_NOON) is False
    assert is_open_now(7, MONDAY_NOON) is None  # nothing a schedule could be read from

    assert weekly_opening_periods(None) is None
    assert weekly_opening_periods(7) is None
    assert weekly_opening_periods(["no entry", {"on": "Someday", "Period": []}]) is None
    week = weekly_opening_periods([{"on": "Tuesday", "Period": [{"begin": "13:00", "end": "18:00"}, {"begin": "08:00"}, {"begin": "08:00", "end": "12:00"}]}])
    assert week == {1: ["08:00–12:00", "13:00–18:00"]}

    assert is_closed_all_day_today({"open_24h": True, "opening_times": night}, MONDAY_NOON) is False
    assert is_closed_all_day_today({"open_24h": False, "opening_times": []}, MONDAY_NOON) is False  # no schedule: unknown, not closed
    assert is_closed_all_day_today({"open_24h": False, "opening_times": night}, MONDAY_NOON) is False
    assert is_closed_all_day_today({"open_24h": False, "opening_times": night}, MONDAY_NOON + timedelta(days=1)) is True


def test_icon_per_status() -> None:
    assert [icon_for_status(s) for s in ("Available", "Occupied", "OutOfService", "Reserved", None)] == [
        "mdi:ev-station", "mdi:car-electric", "mdi:alert-circle-outline", "mdi:help-circle-outline", "mdi:help-circle-outline",
    ]


# ----- labels of the picker ------------------------------------------------------


def test_the_picker_shows_the_price(hass: HomeAssistant) -> None:
    def site(*prices: int | None) -> dict:
        points = [_parse_point(STATION, {**_point(f"E{n}"), "priceCentKwh": price}) for n, price in enumerate(prices)]
        return group_by_location({p["evse_id"]: p for p in points})["AT/DAE/S77"]

    single = site(49)
    assert station_display_label(single["connectors"]["E0"], hass) == (
        "Parkplatz Hauptplatz · 150kW · 1.23km · Available · 49 ct/kWh"
    )
    assert location_display_label(single, hass) == "📍 Parkplatz Hauptplatz (1 charge points) · 1.23km · 49 ct/kWh"
    assert location_display_label(site(59, 49), hass).endswith(" · from 49 ct/kWh")
    assert location_display_label(site(None), hass).endswith("km")


# ----- diagnostics ---------------------------------------------------------------


async def test_diagnostics_download_of_a_radius_entry(hass: HomeAssistant, aioclient_mock, enable_custom_integrations) -> None:
    entry = _entry(hass, {**RADIUS, CONF_API_KEY: "my-secret-key", "name": "At home", "location": ""}, unique_id="radius_47.07")
    _serve(aioclient_mock, _point("E1"), _point("E2", "CHARGING"))
    await _setup(hass, entry)
    result = await async_get_config_entry_diagnostics(hass, entry)
    text = json.dumps(result)  # the download is a JSON file
    assert not any(secret in text for secret in ("my-secret-key", "At home", "47.07", "15.44", "Hauptplatz 1"))
    assert (result["entry"]["title"], result["entry"]["unique_id"]) == (REDACTED, REDACTED)
    assert result["entry"]["data"]["api_key"] == REDACTED and result["entry"]["data"]["location"] == ""
    info = result["coordinators"]["coordinator"]
    assert (info["last_update_success"], info["last_exception"], info["update_interval_seconds"]) == (True, None, 300)
    assert info["data"]["count_total"] == 2
    entities = {e["unique_id"]: e for e in result["entities"]}
    assert entities[f"{DOMAIN}_loc_{entry.entry_id}_AT/DAE/S77"]["state"] == REDACTED  # the state of a marker is a distance
    assert entities[f"{entry.entry_id}_free"]["state"] == "1"


async def test_diagnostics_download_of_an_entry_that_is_not_loaded(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title="Test", data=RADIUS)
    entry.add_to_hass(hass)
    er.async_get(hass).async_get_or_create("sensor", DOMAIN, f"{entry.entry_id}_free", config_entry=entry)
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert (result["entry"]["unique_id"], result["coordinators"]) == (None, {})
    assert [(e["state"], e["attributes"]) for e in result["entities"]] == [(None, None)]


def test_diagnostics_values_are_json_safe_and_short() -> None:
    @dataclass
    class _Point:
        latitude: float
        label: str

    assert _compact(_Point(46.9, "x")) == {"latitude": REDACTED, "label": "x"}
    assert _compact({"favorite_name": "Arbeit", 7: "seven"}) == {"favorite_name": REDACTED, "7": "seven"}
    assert _compact(datetime(2026, 4, 1, 12, tzinfo=timezone.utc)) == "2026-04-01T12:00:00+00:00"
    assert _compact(date(2026, 4, 1)) == "2026-04-01"
    assert _compact(timedelta(minutes=2)) == 120.0
    assert _compact((1, 2.5, True, None)) == [1, 2.5, True, None]
    assert _compact(b"raw") == "b'raw'"
    text = _compact("x" * (MAX_TEXT + 50))
    assert (len(text), text[-1]) == (MAX_TEXT + 1, "…")
    many = _compact(list(range(MAX_ITEMS + 5)))
    assert (len(many), many[-1]) == (MAX_ITEMS + 1, f"… 5 more ({MAX_ITEMS + 5} total)")
    keys = _compact({f"k{n}": n for n in range(MAX_ITEMS + 2)})
    assert (len(keys), keys["…"]) == (MAX_ITEMS + 1, f"2 more keys ({MAX_ITEMS + 2} total)")
    nested: dict = {}
    level = nested
    for _ in range(12):
        level["deeper"] = {}
        level = level["deeper"]
    assert "…" in json.dumps(_compact(nested), ensure_ascii=False)

    class _Coordinator:
        last_update_success = False
        last_exception = OSError("https://example.invalid/?key=secret")
        update_interval = None
        data = None

    assert _coordinator_info(_Coordinator()) == {
        "last_update_success": False, "last_exception": "OSError", "update_interval_seconds": None, "data": None,
    }


# ----- conditions ----------------------------------------------------------------


def _favorite(hass: HomeAssistant, platform: str = DOMAIN, name: str = "favorite", kind: str = "status") -> str:
    entry = MockConfigEntry(domain=platform, title=name)
    entry.add_to_hass(hass)
    return er.async_get(hass).async_get_or_create(
        "sensor", platform, f"{entry.entry_id}_{kind}", config_entry=entry, suggested_object_id=name
    ).entity_id


async def _passes(hass: HomeAssistant, name: str, entity_ids) -> list:
    calls = async_mock_service(hass, "test", name)
    assert await async_setup_component(hass, "automation", {"automation": {
        "alias": name, "trigger": {"trigger": "event", "event_type": "check_now"},
        "condition": {"condition": f"ladestellen_at.{name}", "target": {"entity_id": entity_ids}},
        "action": {"action": f"test.{name}"},
    }})
    await hass.async_block_till_done()
    assert hass.states.get(f"automation.{name}") is not None, "the automation was rejected"
    return calls


async def _check(hass: HomeAssistant, calls: list) -> bool:
    before = len(calls)
    hass.bus.async_fire("check_now")
    await hass.async_block_till_done()
    return len(calls) > before


async def test_condition_favorite_available_ignores_other_entities(hass: HomeAssistant, enable_custom_integrations) -> None:
    assert set(await condition.async_get_conditions(hass)) == {"is_favorite_available", "is_favorite_occupied"}
    favorite = _favorite(hass)
    foreign = _favorite(hass, "another_integration", "foreign")
    price = _favorite(hass, name="price", kind="price")  # ours, but not a status
    hass.states.async_set(favorite, "Occupied", {"site_status": "occupied"})
    hass.states.async_set(foreign, "Available", {"site_status": "available"})
    hass.states.async_set(price, "49", {"site_status": "available"})
    calls = await _passes(hass, "is_favorite_available", [favorite, foreign, price])
    assert await _check(hass, calls) is False
    hass.states.async_set(favorite, "Available", {"site_status": "available"})
    assert await _check(hass, calls) is True


async def test_condition_favorite_occupied(hass: HomeAssistant, enable_custom_integrations) -> None:
    site = _favorite(hass, name="site", kind="available")  # the summary sensor of a favorite site
    hass.states.async_set(site, "2", {"site_status": "available"})
    calls = await _passes(hass, "is_favorite_occupied", site)
    assert await _check(hass, calls) is False
    hass.states.async_set(site, "0", {"site_status": "occupied"})
    assert await _check(hass, calls) is True


# ----- an older Home Assistant ---------------------------------------------------


@pytest.mark.parametrize(("module", "attribute"), [(trigger, "TRIGGERS"), (condition, "CONDITIONS")])
def test_old_home_assistant_offers_nothing_and_still_loads(monkeypatch, module, attribute: str) -> None:
    try:
        monkeypatch.setitem(sys.modules, "homeassistant.helpers.automation", None)  # the import fails
        assert getattr(importlib.reload(module), attribute) == {}
    finally:
        monkeypatch.undo()
        assert getattr(importlib.reload(module), attribute)
