"""Home Assistant's own Nord Pool: its service works only when its config entry is loaded.

The stand-in has core's order: the service is registered first, the sensor gets its value while the
entry is still being set up, and the service refuses every call until the entry is loaded.
"""

import pytest
from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntryState, ConfigFlow
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import service
from pytest_homeassistant.common import (
    MockConfigEntry,
    MockModule,
    MockPlatform,
    mock_config_flow,
    mock_integration,
    mock_platform,
)

from custom_components.paperboard.data import PriceProvider


class Price(SensorEntity):
    _attr_unique_id = "SE3-current"
    _attr_native_value = 0.5


class NordPool:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass, self.answers, self.down = hass, [], False
        mock_integration(hass, MockModule(
            "nordpool", async_setup=self._setup, async_setup_entry=self._setup_entry,
            async_unload_entry=self._unload))
        mock_platform(hass, "nordpool.config_flow")
        mock_platform(hass, "nordpool.sensor", MockPlatform(async_setup_entry=self._sensors))
        self.entry = MockConfigEntry(domain="nordpool", data={"currency": "SEK"})
        self.entry.add_to_hass(hass)
        self.entity = er.async_get(hass).async_get_or_create(
            "sensor", "nordpool", "SE3-current", config_entry=self.entry).entity_id

    async def _setup(self, hass, _config) -> bool:
        hass.services.async_register("nordpool", "get_prices_for_date", self._prices,
                                     supports_response=SupportsResponse.ONLY)
        return True

    async def _setup_entry(self, hass, entry) -> None:
        await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])

    async def _unload(self, hass, entry) -> None:
        await hass.config_entries.async_unload_platforms_or_raise(entry, ["sensor"])

    async def _sensors(self, _hass, _entry, add, *_args) -> None:
        add([Price()])

    async def _prices(self, call: ServiceCall):
        try:
            service.async_get_config_entry(self.hass, "nordpool", call.data["config_entry"])
            if self.down:
                raise HomeAssistantError("connection_error")
        except HomeAssistantError:
            self.answers.append("refused")
            raise
        self.answers.append("prices")
        day = call.data["date"]
        return {"SE3": [{"start": f"{day}T00:00:00+00:00", "end": f"{day}T01:00:00+00:00",
                         "price": 500.0}]}


@pytest.fixture
def nordpool(hass: HomeAssistant):
    class Flow(ConfigFlow):
        VERSION = 1

    with mock_config_flow("nordpool", Flow):
        yield NordPool(hass)


async def _settle(hass: HomeAssistant) -> None:
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_prices_come_when_nordpool_has_loaded_after_paperboard(
        hass: HomeAssistant, nordpool: NordPool) -> None:
    provider = PriceProvider(hass, nordpool.entity)
    stop = provider.async_start()
    await _settle(hass)
    assert not provider.series().points
    assert await hass.config_entries.async_setup(nordpool.entry.entry_id)
    await _settle(hass)
    assert nordpool.entry.state is ConfigEntryState.LOADED
    assert len(provider.series().points) == 2
    assert nordpool.answers == ["prices", "prices"], "one call a day, none of them too early"
    stop()


async def test_a_reload_keeps_the_prices_and_a_failed_fetch_too(
        hass: HomeAssistant, nordpool: NordPool) -> None:
    assert await hass.config_entries.async_setup(nordpool.entry.entry_id)
    provider = PriceProvider(hass, nordpool.entity)
    stop = provider.async_start()
    await _settle(hass)
    before = provider.series()
    assert before.points
    assert await hass.config_entries.async_unload(nordpool.entry.entry_id)
    await provider.async_refresh()  # the 30 minute timer while Nord Pool is away
    assert provider.series() is before
    nordpool.down = True
    nordpool.answers.clear()
    assert await hass.config_entries.async_setup(nordpool.entry.entry_id)
    await _settle(hass)
    assert nordpool.answers == ["refused", "refused"] and provider.series() is before
    nordpool.down = False
    assert await hass.config_entries.async_reload(nordpool.entry.entry_id)
    await _settle(hass)
    assert provider.series() is not before and provider.series().points
    stop()


async def test_nothing_is_asked_after_the_stop(hass: HomeAssistant, nordpool: NordPool) -> None:
    provider = PriceProvider(hass, nordpool.entity)
    provider.async_start()()
    await _settle(hass)
    nordpool.answers.clear()
    assert await hass.config_entries.async_setup(nordpool.entry.entry_id)
    await _settle(hass)
    assert nordpool.answers == []


async def test_a_nordpool_entry_that_is_gone(hass: HomeAssistant, nordpool: NordPool) -> None:
    provider = PriceProvider(hass, nordpool.entity)
    provider._core_entry = "removed"
    stop = provider.async_start()
    await _settle(hass)
    provider._entry_changed()
    await _settle(hass)
    assert not provider.series().points
    stop()
