"""Plays hours of use through shell/battery.py, with the load and noise seen on the tablet. Runs anywhere: python scripts/test-battery.py"""
import random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "shell"))
from battery import CHARGE, OHM, PERCENT, follow, from_voltage


def resting(p):
    for (v1, p1), (v2, p2) in zip(CHARGE, CHARGE[1:]):
        if p <= p2:
            return v1 + (v2 - v1) * (p - p1) / (p2 - p1)
    return CHARGE[-1][0]


def play(start, hours, amps, offset=0, asleep=None):
    """The numbers shown, the old way of guessing, and the real charge, once a minute."""
    real, counter, state, shown, old, truth = start, -13800., None, [], [], []
    for minute in range(int(hours * 60)):
        i = amps + random.uniform(-.25, .25)
        real += i * 1e4 / 60 / PERCENT
        counter += i * 1e4 / 60
        if real <= 0 or real >= 100:
            break
        if asleep and asleep[0] < minute < asleep[1]:
            continue
        guess = from_voltage(resting(real) + offset + random.gauss(0, .008) + i * (.17 - OHM))
        state = follow(state, minute * 60, int(counter), guess)
        shown.append(state["shown"]), old.append(round(guess)), truth.append(real)
    return shown, old, truth


def backwards(numbers, sign):
    return sum((b - a) * sign < 0 for a, b in zip(numbers, numbers[1:]))


for seed in range(200):
    random.seed(seed)
    for name, sign, args in (("use", -1, (90, 7, -.6)), ("charge", 1, (20, 6, .6)), ("sleep", -1, (80, 9, -.3, 0, (60, 400))), ("off", -1, (70, 5, -.6, .02))):
        shown, old, truth = play(*args)
        assert not backwards(shown, sign), (name, seed)
        wrong = max(abs(a - b) for a, b in zip(shown[30:], truth[30:]))
        assert wrong < 7, (name, seed, wrong)  # half full, the voltage hardly changes; voltage only: 13
        if not seed:
            print(f"{name}: wrong way {backwards(shown, sign)} times (voltage only: {backwards(old, sign)}), at most {wrong:.1f} % off")
state = follow(dict(start=90, seen=500, time=0, counted=-20, shown=70), 60, 0, 40)
assert state["shown"] == 40  # the counter was reset
print("ok")
