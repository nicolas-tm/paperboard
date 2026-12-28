"""After a restart of Home Assistant the forecast comes as soon as the weather does (#9)."""

from datetime import timedelta

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.paperboard.data import ForecastCache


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
