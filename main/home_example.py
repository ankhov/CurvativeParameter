"""Regenerate the landing page snapshot with python -m main.home_example."""
import json
import math
from functools import lru_cache
from pathlib import Path

from . import thermo

SYSTEM = "1-Chlorobutane(1) + Ethanol(2)"
TEMPERATURE = 278.15
DATA = Path(__file__).parent / "data"
SNAPSHOT = DATA / "home_example.json"


@lru_cache(maxsize=1)
def example():
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def build(points):
    x, g = zip(*points)
    a, b = thermo.least_squares(x, g, TEMPERATURE)
    _, metrics = thermo.evaluate(a, b, x, g, TEMPERATURE)
    methods = {}
    for key in thermo.METHODS:
        options = {"seed": 42} if key == "annealing" else {}
        run = thermo.optimize(key, x, g, TEMPERATURE, **options)
        # Sample in logarithmic time, retaining both endpoints of each run.
        trace = []
        for step, mse in zip(run.history["it"], run.history["f"]):
            if trace and step < trace[-1][0] * 1.12 and step != run.iterations:
                continue
            trace.append([step, round(math.sqrt(mse), 6)])
        methods[key] = trace
    return {"system": SYSTEM, "temperature": TEMPERATURE, "points": points,
            "rt": thermo.R * TEMPERATURE, "a12": a, "a21": b,
            "rmse": metrics["rmse"], "methods": methods}


if __name__ == "__main__":
    source = json.loads((DATA / "reference_points.json").read_text(encoding="utf-8"))
    result = build(source[SYSTEM][str(TEMPERATURE)])
    SNAPSHOT.write_text(json.dumps(result) + "\n", encoding="utf-8")
