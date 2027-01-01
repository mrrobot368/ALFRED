"""Weather from Open-Meteo, a free service that needs no account or key."""

from .web import LookupFailed, get_json

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
DAYS = 3

# WMO weather interpretation codes, as documented by Open-Meteo.
CONDITIONS = {
    0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast",
    45: "fog", 48: "freezing fog",
    51: "light drizzle", 53: "drizzle", 55: "heavy drizzle",
    56: "light freezing drizzle", 57: "freezing drizzle",
    61: "light rain", 63: "rain", 65: "heavy rain",
    66: "light freezing rain", 67: "freezing rain",
    71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains",
    80: "light showers", 81: "showers", 82: "violent showers",
    85: "light snow showers", 86: "snow showers",
    95: "thunderstorm", 96: "thunderstorm with hail", 99: "thunderstorm with heavy hail",
}


def _find(place: str) -> dict:
    """Find a place. "Paris, Texas" narrows by region or country."""
    name, *hints = [part.strip().casefold() for part in place.split(",")]
    hints = [hint for hint in hints if hint]
    results = get_json(GEOCODE_URL, {"name": name, "count": "20", "language": "en"}).get("results") or []
    for result in results:
        areas = {str(result.get(field, "")).casefold() for field in ("admin1", "country", "country_code")}
        if all(hint in areas for hint in hints):
            return result
    raise LookupFailed("No such place found. Try a city name, or a city and country such as Paris, France.")


def _whole(value) -> str:
    return "?" if value is None else str(round(value))


def report(place: str, units: str = "metric") -> str:
    metric = units == "metric"
    try:
        found = _find(place)
        data = get_json(FORECAST_URL, {
            "latitude": str(float(found["latitude"])),
            "longitude": str(float(found["longitude"])),
            "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "timezone": "auto",
            "forecast_days": str(DAYS),
            "temperature_unit": "celsius" if metric else "fahrenheit",
            "wind_speed_unit": "kmh" if metric else "mph",
        })
        degree, speed = ("°C", "km/h") if metric else ("°F", "mph")
        where = ", ".join(dict.fromkeys(  # Skip repeats such as "Madrid, Madrid".
            str(found[field]) for field in ("name", "admin1", "country") if found.get(field)
        ))
        now, daily = data["current"], data["daily"]
        lines = [
            f"{where}: {CONDITIONS.get(now['weather_code'], 'unknown')}, {_whole(now['temperature_2m'])}{degree} "
            f"(feels like {_whole(now['apparent_temperature'])}{degree}), wind {_whole(now['wind_speed_10m'])} {speed}"
        ]
        for date, code, low, high, rain in zip(
            daily["time"], daily["weather_code"], daily["temperature_2m_min"],
            daily["temperature_2m_max"], daily["precipitation_probability_max"],
        ):
            lines.append(
                f"{date}: {CONDITIONS.get(code, 'unknown')}, {_whole(low)} to {_whole(high)}{degree}, "
                f"chance of rain or snow {_whole(rain)}%"
            )
        return "\n".join([*lines, "Weather data by Open-Meteo.com"])
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise LookupFailed("The weather service sent an unexpected reply. Try again later.") from exc
