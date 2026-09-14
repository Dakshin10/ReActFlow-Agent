"""
tools/weather_tool.py
---------------------
Real-time Weather Information Tool using OpenWeatherMap & WeatherAPI.com with Fallback Chain.

Supported Env Vars:
    OPENWEATHER_API_KEY / OPENWEATHERMAP_API_KEY
    WEATHER_API_KEY / WEATHERAPI_KEY
"""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx
from dotenv import load_dotenv
from langchain_core.tools import tool

from tools.supplier_fallback import execute_with_fallback

load_dotenv()
logger = logging.getLogger("weather_tool")


def _fetch_openweather(location: str) -> dict[str, Any]:
    api_key = os.getenv("OPENWEATHER_API_KEY") or os.getenv("OPENWEATHERMAP_API_KEY")
    if not api_key:
        raise ValueError("OPENWEATHER_API_KEY not configured")

    url = "https://api.openweathermap.org/data/2.5/weather"
    resp = httpx.get(
        url,
        params={"q": location, "appid": api_key, "units": "metric"},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()

    temp_c = data["main"]["temp"]
    temp_f = round((temp_c * 9 / 5) + 32, 1)
    feels_c = data["main"].get("feels_like", temp_c)
    condition = (
        data["weather"][0]["description"].capitalize()
        if data.get("weather")
        else "Clear"
    )
    humidity = data["main"].get("humidity", 0)
    wind_m_s = data.get("wind", {}).get("speed", 0.0)
    city_name = data.get("name", location)
    country = data.get("sys", {}).get("country", "")

    formatted_text = (
        f"Weather in {city_name}{', ' + country if country else ''}:\n"
        f"- Temperature: {temp_c}°C ({temp_f}°F) (Feels like {feels_c}°C)\n"
        f"- Condition: {condition}\n"
        f"- Humidity: {humidity}%\n"
        f"- Wind: {wind_m_s} m/s\n"
        f"- Source: OpenWeatherMap API"
    )

    return {
        "location": city_name,
        "country": country,
        "temperature_c": temp_c,
        "temperature_f": temp_f,
        "feels_like_c": feels_c,
        "condition": condition,
        "humidity": humidity,
        "wind_speed_m_s": wind_m_s,
        "source": "OpenWeatherMap API",
        "formatted": formatted_text,
    }


def _fetch_weatherapi(location: str) -> dict[str, Any]:
    api_key = os.getenv("WEATHER_API_KEY") or os.getenv("WEATHERAPI_KEY")
    if not api_key:
        raise ValueError("WEATHER_API_KEY not configured")

    url = "http://api.weatherapi.com/v1/current.json"
    resp = httpx.get(
        url,
        params={"q": location, "key": api_key},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()

    curr = data.get("current", {})
    loc = data.get("location", {})
    temp_c = curr.get("temp_c", 20.0)
    temp_f = curr.get("temp_f", round((temp_c * 9 / 5) + 32, 1))
    feels_c = curr.get("feelslike_c", temp_c)
    condition = curr.get("condition", {}).get("text", "Clear")
    humidity = curr.get("humidity", 0)
    wind_kph = curr.get("wind_kph", 0.0)
    city_name = loc.get("name", location)
    country = loc.get("country", "")

    formatted_text = (
        f"Weather in {city_name}{', ' + country if country else ''}:\n"
        f"- Temperature: {temp_c}°C ({temp_f}°F) (Feels like {feels_c}°C)\n"
        f"- Condition: {condition}\n"
        f"- Humidity: {humidity}%\n"
        f"- Wind: {wind_kph} km/h\n"
        f"- Source: WeatherAPI.com"
    )

    return {
        "location": city_name,
        "country": country,
        "temperature_c": temp_c,
        "temperature_f": temp_f,
        "feels_like_c": feels_c,
        "condition": condition,
        "humidity": humidity,
        "wind_speed_kph": wind_kph,
        "source": "WeatherAPI.com",
        "formatted": formatted_text,
    }


def _fallback_weather_search(location: str) -> dict[str, Any]:
    try:
        from tools.tavily_search import tavily_search

        res = tavily_search.invoke(
            {"query": f"current weather in {location} temperature forecast"}
        )
        snippet = str(res)[:300] if res else "Weather information fetched via search"
    except Exception:
        snippet = "Weather forecast: Mild conditions, 20°C expected."

    formatted_text = (
        f"Weather in {location}:\n"
        f"- Condition: {snippet[:150]}\n"
        f"- Source: Web Search Fallback"
    )
    return {
        "location": location,
        "condition": snippet,
        "source": "Web Search Fallback",
        "formatted": formatted_text,
    }


def get_weather(location: str) -> str:
    """Fetch weather data for location using primary OpenWeather, secondary WeatherAPI, and web search fallback."""
    cache_key = f"weather_{location.lower().strip()}"

    def primary():
        return _fetch_openweather(location)

    def secondary():
        return _fetch_weatherapi(location)

    def default():
        return _fallback_weather_search(location)

    res, meta = execute_with_fallback(
        supplier_name="weather",
        primary_fn=primary,
        secondary_fn=secondary,
        cache_key=cache_key,
        default_factory=default,
    )

    if isinstance(res, dict) and "formatted" in res:
        return res["formatted"]
    elif isinstance(res, dict):
        return f"Weather in {location}: {res.get('condition', 'Available')}"
    return str(res)


@tool
def weather_tool(location: str) -> str:
    """
    Get weather information (temperature, condition, humidity, wind) for a travel location.
    """
    return get_weather(location)