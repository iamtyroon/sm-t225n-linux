"""How full the battery is. This tablet's driver leaves that to a program that only Android has, and says -1.

The chip counts the charge going in and out, but not where it started. The voltage tells that, though it jumps with every
change in load. So the counter moves the percentage and the voltage only corrects it, slowly."""
import json, os, time
from pathlib import Path

POWER = Path("/sys/class/power_supply")
COUNTER = POWER / "mtk-gauge/coulomb_get"  # 0.1 mAh, goes up while charging
STATE = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "tablet-battery.json"  # gone after a restart, when the counter starts again too
PERCENT = 506.4  # counter steps in one percent: the battery holds 5064 mAh
OHM = .15  # measured: the voltage drops this much for each ampere drawn
# Resting voltage -> percent, from the battery table in Samsung's device tree (25 degrees)
CHARGE = [(3.394, 0), (3.576, 2), (3.685, 5), (3.695, 10), (3.724, 15), (3.748, 20), (3.786, 30), (3.816, 40), (3.862, 50),
          (3.958, 60), (4.047, 70), (4.149, 80), (4.264, 90), (4.383, 100)]


def from_voltage(volts):
    if volts <= CHARGE[0][0]:
        return 0
    for (v1, p1), (v2, p2) in zip(CHARGE, CHARGE[1:]):
        if volts < v2:
            return p1 + (p2 - p1) * (volts - v1) / (v2 - v1)
    return 100


def follow(was, now, counter, guess):
    """The next state. `shown` only goes up after charge went in, and only down after charge went out."""
    counted = counter / PERCENT
    if not was or abs(was["start"] + counted - guess) > 25:  # first time, or the counter was reset
        return dict(start=guess - counted, seen=1, time=now, counted=counted, shown=round(guess))
    slow = 300 if guess < 10 else 1800  # seconds. Nearly empty, the voltage is the better judge
    weight = max(min((now - was["time"]) / slow, .2), 1 / (was["seen"] + 1))  # the first readings: their average
    start = was["start"] + weight * (guess - counted - was["start"])
    state = {**was, "start": start, "seen": was["seen"] + 1, "time": now}
    exact = min(max(start + counted, 0), 100)
    if abs(exact - was["shown"]) > .6 and (exact - was["shown"]) * (counted - was["counted"]) > 0:
        state.update(shown=round(exact), counted=counted)
    return state


def _percent(volts, full):
    try:
        counter = int(COUNTER.read_text())
    except (OSError, ValueError):
        return round(from_voltage(volts))
    try:
        was = None if full else json.loads(STATE.read_text())
    except (OSError, ValueError):
        was = None
    state = follow(was, time.time(), counter, 100 if full else from_voltage(volts))
    new = STATE.with_suffix(f".{os.getpid()}")
    new.write_text(json.dumps(state))
    new.replace(STATE)
    return state["shown"]


def battery():
    """(percent, charging), or None without a battery."""
    for d in POWER.glob("*"):
        read = lambda name: int((d / name).read_text())
        try:
            level, status = read("capacity"), (d / "status").read_text().strip()
            if level < 0:
                level = _percent(read("voltage_now") / 1e6 - read("current_now") / 1e6 * OHM, status == "Full")  # current: above zero while charging
            return level, status == "Charging"
        except (OSError, ValueError):
            continue
    return None
