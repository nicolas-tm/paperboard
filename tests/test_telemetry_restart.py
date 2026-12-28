"""What the panel said in its last poll outlives a restart: battery in the footer, its size (#9)."""

from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.paperboard.const import CONF_PROFILE, DOMAIN, SUBENTRY_SCREEN
from custom_components.paperboard.devices import (
    CHECKIN_SAVE_DELAY,
    DeviceStore,
    new_device,
)
from custom_components.paperboard.renderer import ScreenRenderer
from scripts import fake_trmnl
from scripts.fake_trmnl import FakeTrmnl
from tests.conftest import SCREEN_DATA


async def _auto_entry(hass: HomeAssistant) -> MockConfigEntry:
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain=DOMAIN, options={"refresh_rate": 900}, subentries_data=[
        ConfigSubentryData(data={**SCREEN_DATA, CONF_PROFILE: "auto"},
                           subentry_type=SUBENTRY_SCREEN, title="Hallen", unique_id=None,
                           subentry_id="screen1")])
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


async def _paired(hass: HomeAssistant, client, **panel) -> FakeTrmnl:
    await hass.services.async_call("button", "press",
                                   {"entity_id": "button.hallen_pair_device"}, blocking=True)
    dev = FakeTrmnl(client, **panel)
    assert (await dev.setup())["status"] == 200
    return dev


async def _restart(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)


def _battery(entry: MockConfigEntry) -> int | None:
    """The value the footer draws."""
    return entry.runtime_data.renderers["screen1"].snapshot().battery


async def test_first_picture_after_a_restart_has_the_battery(
        hass: HomeAssistant, hub_entry, hass_client_no_auth) -> None:
    dev = await _paired(hass, await hass_client_no_auth(), battery_v="3.95")
    await dev.display()
    drawn = []
    real = ScreenRenderer.snapshot

    def snapshot(self):  # what each picture is drawn from
        drawn.append(real(self))
        return drawn[-1]

    with patch.object(ScreenRenderer, "snapshot", snapshot):
        await _restart(hass, hub_entry)  # and no poll after it
    assert [s.battery for s in drawn] == [70] * len(drawn) and drawn
    assert hass.states.get("sensor.hallen_battery").state == "70"
    assert hass.states.get("sensor.hallen_firmware").state == dev.fw_version


async def test_a_new_poll_replaces_the_kept_value(
        hass: HomeAssistant, hub_entry, hass_client_no_auth) -> None:
    dev = await _paired(hass, await hass_client_no_auth(), battery_v="3.95")
    await dev.display()
    await _restart(hass, hub_entry)
    dev.battery_v = "3.70"
    await dev.display()
    assert _battery(hub_entry) == 20
    await _restart(hass, hub_entry)
    assert _battery(hub_entry) == 20


async def test_a_panel_that_stops_sending_a_battery_shows_none(
        hass: HomeAssistant, hub_entry, hass_client_no_auth) -> None:
    client = await hass_client_no_auth()
    dev = await _paired(hass, client, battery_v="3.95")
    await dev.display()
    headers = dev.display_headers()
    del headers["Battery-Voltage"]
    assert (await client.get("/api/display", headers=headers)).status == 200
    await _restart(hass, hub_entry)
    assert _battery(hub_entry) is None
    assert hass.states.get("sensor.hallen_battery").state == "unknown"


async def test_a_panel_that_never_polled_shows_none(hass: HomeAssistant, hub_entry) -> None:
    await _restart(hass, hub_entry)
    assert _battery(hub_entry) is None


async def test_the_access_key_is_never_kept_with_the_values(
        hass: HomeAssistant, hub_entry, hass_client_no_auth, hass_storage) -> None:
    dev = await _paired(hass, await hass_client_no_auth())
    await dev.display()
    await hub_entry.runtime_data.devices.async_flush()
    kept = hass_storage[f"paperboard.{hub_entry.entry_id}.telemetry"]["data"]
    assert kept["screen1"]["Battery-Voltage"] == dev.battery_v
    assert dev.api_key not in str(kept) and dev.mac not in str(kept)


async def test_a_poll_is_saved_without_an_unload(
        hass: HomeAssistant, freezer: FrozenDateTimeFactory, hub_entry, hass_client_no_auth,
        hass_storage) -> None:
    """Home Assistant does not unload integrations when it stops: the delayed save does it."""
    dev = await _paired(hass, await hass_client_no_auth(), battery_v="3.95")
    await dev.display()
    freezer.tick(CHECKIN_SAVE_DELAY + 1)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    kept = hass_storage[f"paperboard.{hub_entry.entry_id}.telemetry"]["data"]
    assert kept["screen1"]["Battery-Voltage"] == "3.95"


async def test_an_older_release_can_still_read_the_paired_devices(
        hass: HomeAssistant, hub_entry, hass_client_no_auth, hass_storage) -> None:
    """0.4.3 fails to load on a field it doesn't know, so that file keeps its fields."""
    dev = await _paired(hass, await hass_client_no_auth())
    await dev.display()
    await hub_entry.runtime_data.devices.async_flush()
    saved = hass_storage[f"paperboard.{hub_entry.entry_id}.devices"]["data"]["screen1"]
    assert set(saved) == {"mac", "api_key", "friendly_id", "last_checkin", "last_rate", "last_ip"}


@pytest.mark.parametrize("data", [None, {}, {"screen1": None}, {"screen1": "text"},
                                  {"gone": {"Battery-Voltage": "3.95"}}])
async def test_a_file_without_usable_values_does_not_stop_the_start(
        hass: HomeAssistant, hub_entry, hass_client_no_auth, hass_storage, data) -> None:
    dev = await _paired(hass, await hass_client_no_auth())
    await dev.display()
    assert await hass.config_entries.async_unload(hub_entry.entry_id)
    key = f"paperboard.{hub_entry.entry_id}.telemetry"
    if data is None:
        hass_storage.pop(key)
    else:
        hass_storage[key]["data"] = data
    assert await hass.config_entries.async_setup(hub_entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _battery(hub_entry) is None
    assert hub_entry.runtime_data.devices.telemetry == {}  # nor kept for a screen that is gone
    assert (await dev.display())["status"] == 0


async def test_values_follow_the_panel_not_the_screen(hass: HomeAssistant) -> None:
    store = DeviceStore(hass, "e")
    a, b = "02:00:00:00:00:0A", "02:00:00:00:00:0B"
    values = {"Battery-Voltage": "3.95"}

    def poll(sid):
        store.record_checkin(sid, 1.0, 900, None, dict(values))

    store.bind("one", new_device(a))
    poll("one")
    store.bind("one", new_device(a))  # the same panel, paired again
    assert store.telemetry == {"one": values}
    store.bind("one", new_device(b))  # another panel on this screen
    assert store.telemetry == {}
    poll("one")
    store.bind("two", new_device(b))  # that panel moves to another screen
    assert store.telemetry == {}
    poll("two")
    poll("nobody")  # a screen without a panel keeps nothing
    assert store.telemetry == {"two": values}
    store.record_checkin("two", 2.0, 900)  # no values given: the old ones stay
    assert store.telemetry == {"two": values}
    store.forget("two")
    assert store.telemetry == {}
    await store.async_flush()


# The model decides; the size does when nobody knows the model. "v2" is 1872x1404.
@pytest.mark.parametrize(("model", "width", "height"),
                         [("v2", 1872, 1404), ("v2", 800, 480),
                          ("a_model_nobody_knows", 1872, 1404)])
async def test_first_picture_after_a_restart_has_the_panels_size(
        hass: HomeAssistant, hass_client_no_auth, model, width, height) -> None:
    entry = await _auto_entry(hass)
    client = await hass_client_no_auth()
    with patch.object(fake_trmnl, "MODEL", model):
        dev = await _paired(hass, client)
        await client.get("/api/display", headers=dev.display_headers()
                         | {"Width": str(width), "Height": str(height)})
    await hass.async_block_till_done(wait_background_tasks=True)
    await _restart(hass, entry)
    png = entry.runtime_data.screens["screen1"].frame.png
    assert (int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")) == (1872, 1404)
