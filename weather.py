"""Court weather via Open-Meteo. No API key."""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from schedule import TZ

GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST = "https://api.open-meteo.com/v1/forecast"
CACHE_TTL = 30 * 60
_cache: dict[str, tuple[float, dict]] = {}

WEATHER_HE = {
    0: "שמש בהיר",
    1: "בהיר בעיקר",
    2: "מעונן חלקית",
    3: "מעונן",
    45: "ערפל",
    48: "ערפל",
    51: "טפטוף קל",
    53: "טפטוף",
    55: "טפטוף חזק",
    56: "טפטוף",
    57: "טפטוף",
    61: "גשם קל",
    63: "גשם",
    65: "גשם חזק",
    66: "גשם",
    67: "גשם חזק",
    71: "שלג קל",
    73: "שלג",
    75: "שלג",
    77: "שלג",
    80: "ממטרים קלים",
    81: "ממטרים",
    82: "ממטרים חזקים",
    85: "ממטרי שלג",
    86: "ממטרי שלג",
    95: "סופת רעמים",
    96: "סופת רעמים",
    99: "סופת רעמים",
}


def _cache_get(key: str) -> dict | None:
    hit = _cache.get(key)
    if not hit:
        return None
    ts, value = hit
    if time.time() - ts > CACHE_TTL:
        _cache.pop(key, None)
        return None
    return value


def _cache_set(key: str, value: dict) -> dict:
    _cache[key] = (time.time(), value)
    return value


def _http_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "TennisMate/1.0"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _queries(location: str, address: str) -> list[str]:
    seen: list[str] = []
    for raw in (address, location):
        text = " ".join((raw or "").split()).strip(" ,")
        if not text:
            continue
        for piece in (text, text.split(",")[-1].strip()):
            cleaned = (
                piece.replace("מגרשי הטניס", "")
                .replace("מגרש הטניס", "")
                .replace("מגרש", "")
                .strip(" ,")
            )
            for item in (piece, cleaned):
                if item and item not in seen:
                    seen.append(item)
    return seen


def geocode(location: str, address: str) -> dict | None:
    for name in _queries(location, address):
        for extra in ({"country": "IL"}, {}):
            params = {"name": name, "count": "1", "language": "he"}
            params.update(extra)
            url = GEOCODE + "?" + urllib.parse.urlencode(params)
            try:
                data = _http_json(url)
            except Exception:
                continue
            results = data.get("results") or []
            if not results:
                continue
            hit = results[0]
            lat = hit.get("latitude")
            lon = hit.get("longitude")
            if lat is None or lon is None:
                continue
            label = hit.get("name") or name
            admin = hit.get("admin1") or ""
            if admin and admin not in label:
                label = f"{label}, {admin}"
            return {"lat": float(lat), "lon": float(lon), "place": label}
    return None


WIND_DIRS_HE = (
    "צפון",
    "צפון-מזרח",
    "מזרח",
    "דרום-מזרח",
    "דרום",
    "דרום-מערב",
    "מערב",
    "צפון-מערב",
)


def weather_label(code: int) -> str:
    return WEATHER_HE.get(int(code), "מזג אוויר משתנה")


def wind_dir_he(deg) -> str | None:
    if deg is None:
        return None
    idx = int((float(deg) % 360) / 45 + 0.5) % 8
    return WIND_DIRS_HE[idx]


def _round_or_none(series: list, idx: int) -> int | None:
    if idx >= len(series) or series[idx] is None:
        return None
    return round(float(series[idx]))


def _parse_game_at(at: str) -> datetime | None:
    raw = (at or "").strip()
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def forecast_for(lat: float, lon: float, game_at: datetime) -> dict | None:
    params = {
        "latitude": f"{lat:.4f}",
        "longitude": f"{lon:.4f}",
        "hourly": "precipitation_probability,weather_code,temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,wind_gusts_10m",
        "forecast_days": "8",
        "timezone": "Asia/Jerusalem",
    }
    url = FORECAST + "?" + urllib.parse.urlencode(params)
    data = _http_json(url)
    hourly = data.get("hourly") or {}
    times = hourly.get("time") or []
    rains = hourly.get("precipitation_probability") or []
    codes = hourly.get("weather_code") or []
    temps = hourly.get("temperature_2m") or []
    hums = hourly.get("relative_humidity_2m") or []
    winds = hourly.get("wind_speed_10m") or []
    dirs = hourly.get("wind_direction_10m") or []
    gusts = hourly.get("wind_gusts_10m") or []
    kick = game_at.replace(minute=0, second=0, microsecond=0)
    hours = [kick + timedelta(hours=offset) for offset in (0, 1, 2)]
    keys = {h.strftime("%Y-%m-%dT%H:00") for h in hours}
    kick_key = kick.strftime("%Y-%m-%dT%H:00")
    rain_vals = []
    wind_vals = []
    gust_vals = []
    code = None
    temp = None
    humidity = None
    wind_deg = None
    for idx, stamp in enumerate(times):
        if stamp not in keys:
            continue
        if idx < len(rains) and rains[idx] is not None:
            rain_vals.append(int(rains[idx]))
        wind = _round_or_none(winds, idx)
        if wind is not None:
            wind_vals.append(wind)
        gust = _round_or_none(gusts, idx)
        if gust is not None:
            gust_vals.append(gust)
        if stamp == kick_key:
            if idx < len(codes) and codes[idx] is not None:
                code = int(codes[idx])
            temp = _round_or_none(temps, idx)
            humidity = _round_or_none(hums, idx)
            if idx < len(dirs) and dirs[idx] is not None:
                wind_deg = float(dirs[idx])
    if not rain_vals and code is None:
        return None
    rain = max(rain_vals) if rain_vals else 0
    if code is None:
        code = 2
    wind = max(wind_vals) if wind_vals else None
    gust = max(gust_vals) if gust_vals else None
    if gust is not None and wind is not None and gust <= wind:
        gust = None
    return {
        "rain": rain,
        "code": code,
        "label": weather_label(code),
        "temp": temp,
        "humidity": humidity,
        "wind": wind,
        "wind_gust": gust,
        "wind_dir": wind_dir_he(wind_deg),
    }


def court_weather(location: str, address: str, at: str) -> dict:
    game_at = _parse_game_at(at)
    if not game_at:
        return {"ok": False, "message": "אין שעת משחק לתחזית."}
    key = f"v2|{location}|{address}|{game_at.strftime('%Y-%m-%dT%H')}"
    cached = _cache_get(key)
    if cached:
        return cached
    geo = geocode(location, address)
    if not geo:
        return {"ok": False, "message": "לא נמצאה תחזית למיקום המגרש."}
    try:
        fc = forecast_for(geo["lat"], geo["lon"], game_at)
    except Exception:
        return {"ok": False, "message": "טעינת התחזית נכשלה."}
    if not fc:
        return {"ok": False, "message": "אין עדיין תחזית לשעת המשחק."}
    payload = {
        "ok": True,
        "place": geo["place"],
        "rain": fc["rain"],
        "label": fc["label"],
        "code": fc["code"],
        "temp": fc["temp"],
        "humidity": fc.get("humidity"),
        "wind": fc.get("wind"),
        "wind_gust": fc.get("wind_gust"),
        "wind_dir": fc.get("wind_dir"),
    }
    return _cache_set(key, payload)
