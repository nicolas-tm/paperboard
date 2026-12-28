"""After a restart of Home Assistant the data comes as soon as its integration does (#9)."""

from datetime import timedelta

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.paperboard.data import CalendarCache, ForecastCache, PriceProvider


async def _weather_starts(hass: HomeAssistant, calls: list[str]) -> None:
    """The weather integration is set up: its action exists and the entity gets a state."""

    async def handler(call: ServiceCall):
        calls.append(call.data["type"])
        return {call.data["entity_id"]: {"forecast": [{"datetime": "2026-12-28T12:00:00+00:00",
                                                        "temperature": 4.0}]}}

    hass.services.async_register("weather", "get_forecasts", handler,
                                 supports_response=SupportsResponse.ONLY)
    hass.states.async_set("weather.home", "cloudy")


async def test_weather_that_starts_after_paperboard(hass: HomeAssistant) -> None:
    hass.states.async_set("weather.home", "unavailable", {"restored": True})  # as at a start
    cache = ForecastCache(hass, "weather.home")
    stop = cache.async_start()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not cache.forecasts.get("daily")
    calls: list[str] = []
    await _weather_starts(hass, calls)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert cache.forecasts["hourly"] and cache.forecasts["daily"]
    stop()


async def test_many_changes_ask_once_in_ten_seconds_and_never_after_the_stop(
        hass: HomeAssistant) -> None:
    calls: list[str] = []
    await _weather_starts(hass, calls)
    cache = ForecastCache(hass, "weather.home")
    stop = cache.async_start()
    await hass.async_block_till_done(wait_background_tasks=True)
    calls.clear()
    for n in range(5):
        hass.states.async_set("weather.home", "cloudy", {"temperature": n})
        await hass.async_block_till_done()
    assert calls == ["hourly", "daily"]
    stop()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=11))
    await hass.async_block_till_done()
    assert calls == ["hourly", "daily"], "the call that waited for the pause was cancelled"


async def test_calendars_that_start_after_paperboard(hass: HomeAssistant) -> None:
    up: list[str] = []
    calls: list[str] = []

    async def handler(call: ServiceCall):
        calls.append(call.data["entity_id"])
        return {c: {"events": [{"start": "2026-12-29", "end": "2026-12-30", "summary": c}]}
                for c in up}

    for name in ("calendar.a", "calendar.b"):
        hass.states.async_set(name, "unavailable", {"restored": True})
    cache = CalendarCache(hass, ["calendar.a", "calendar.b"])
    stop = cache.async_start()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert cache.events == {}
    hass.services.async_register("calendar", "get_events", handler,
                                 supports_response=SupportsResponse.ONLY)
    for name in ("calendar.a", "calendar.b"):
        up.append(name)
        hass.states.async_set(name, "off")
        await hass.async_block_till_done()
    assert set(cache.events) == {"calendar.a"} and len(calls) == 1
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=11))
    await hass.async_block_till_done()
    assert set(cache.events) == {"calendar.a", "calendar.b"} and len(calls) == 2
    hass.states.async_set("calendar.a", "on")  # an event began: the list is the same
    await hass.async_block_till_done()
    assert len(calls) == 2
    stop()


async def test_prices_that_start_after_paperboard_and_no_call_at_a_new_price(
        hass: HomeAssistant, monkeypatch) -> None:
    provider = PriceProvider(hass, "sensor.price")
    provider._core_entry = "x"  # as for Home Assistant's own Nord Pool
    calls: list[int] = []

    async def refresh() -> None:
        calls.append(1)

    monkeypatch.setattr(provider, "async_refresh", refresh)
    stop = provider.async_start()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 1
    for state, wanted in (("unavailable", 1), ("unknown", 1), ("0.51", 2), ("0.62", 2),
                          ("unavailable", 2), ("0.62", 3)):
        hass.states.async_set("sensor.price", state)
        await hass.async_block_till_done(wait_background_tasks=True)
        assert len(calls) == wanted, state
    hass.states.async_remove("sensor.price")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 3
    hass.states.async_set("sensor.price", "0.7")  # an entity that did not exist before
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 4
    hass.states.async_set("sensor.price", "unavailable")
    stop()
    hass.states.async_set("sensor.price", "0.7")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 4
