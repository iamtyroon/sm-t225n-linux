"""The weather for the home screen, from open-meteo.com: free, without an account. It gets the coordinates of the town you choose."""
import json, threading, time, urllib.parse
from pathlib import Path

import themes

TOWN, LAST = themes.CONFIG / "tablet-town.json", Path.home() / ".cache/tablet-weather.json"
OFTEN = 45 * 60  # seconds
# weather codes of the WMO
SKY = {0: ("sun", "Clear"), 1: ("sun", "Mostly clear"), 2: ("cloud-sun", "Partly cloudy"), 3: ("cloudy", "Cloudy"), 45: ("cloud-fog", "Fog"), 48: ("cloud-fog", "Fog"),
       **{c: ("cloud-rain", "Drizzle") for c in (51, 53, 55, 56, 57)}, **{c: ("cloud-rain", "Rain") for c in (61, 63, 65, 66, 67)}, **{c: ("cloud-snow", "Snow") for c in (71, 73, 75, 77, 85, 86)},
       **{c: ("cloud-rain", "Showers") for c in (80, 81, 82)}, **{c: ("cloud-lightning", "Thunderstorm") for c in (95, 96, 99)}}
_busy, _tried = False, 0


def _read(file):
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def place():
    return _read(TOWN)


def last():
    """What was fetched last, unless it is older than a day."""
    w = _read(LAST)
    return w if w and time.time() - w["at"] < 86400 else None


def find(words):
    """[(name shown, town)]"""
    hits = json.loads(themes.fetch("https://geocoding-api.open-meteo.com/v1/search?count=6&name=" + urllib.parse.quote(words))).get("results", [])
    return [(", ".join(x for x in (h["name"], h.get("admin1"), h.get("country")) if x), dict(name=h["name"], lat=round(h["latitude"], 2), lon=round(h["longitude"], 2))) for h in hits]


def choose(town):
    global _tried
    TOWN.write_text(json.dumps(town), encoding="utf-8")
    LAST.unlink(missing_ok=True)
    _tried = 0


def refresh(changed):
    """Fetches it again if it is old, and then calls changed (from another thread)."""
    global _busy, _tried
    town, now = place(), last()
    if _busy or not town or (now and time.time() - now["at"] < OFTEN) or time.time() - _tried < 300:
        return
    _busy, _tried = True, time.time()

    def work():
        global _busy
        try:
            raw = json.loads(themes.fetch(f"https://api.open-meteo.com/v1/forecast?latitude={town['lat']}&longitude={town['lon']}&current=temperature_2m,weather_code&daily=weather_code,temperature_2m_max,temperature_2m_min&forecast_days=5&timezone=auto"))
            icon, text = SKY.get(raw["current"]["weather_code"], ("cloud", ""))
            d = raw["daily"]
            days = [(time.strftime("%a", time.strptime(day, "%Y-%m-%d")), SKY.get(code, ("cloud", ""))[0], round(high), round(low)) for day, code, high, low in zip(d["time"], d["weather_code"], d["temperature_2m_max"], d["temperature_2m_min"])]
            LAST.parent.mkdir(exist_ok=True)
            LAST.write_text(json.dumps(dict(at=time.time(), place=town["name"], temp=round(raw["current"]["temperature_2m"]), icon=icon, text=text, days=days)), encoding="utf-8")
            changed()
        except (OSError, ValueError, KeyError):
            pass  # no internet: the old one stays
        finally:
            _busy = False
    threading.Thread(target=work, daemon=True).start()
