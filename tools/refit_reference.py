"""Rebuild the migration 0024 energy fits from docs/extracted_data/res*.csv."""
import csv
import json
import math
import re
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SITE))
from main.thermo import evaluate, least_squares

DATA = SITE / "main" / "data"
# Table 2 in Garriga et al. (1997) gives x_A. The three series at 333.15 K
# use the first named component (NIST ThermoML, DOI 10.1021/je800535c).
FIRST_COMPONENT = {"res5", "res6", "res7", "res8", "res9"}
# The legacy seed used the tert-butanol label for these eight isobutanol
# records. Their A12 values distinguish them at overlapping temperatures.
MISLABELLED_A12 = {1.316, 1.023, .88, .844, .801, .712, .678, .584}


def read_series(path):
    title, *lines = path.read_text(encoding="utf-8-sig").strip().splitlines()
    system = re.sub(r"\s+\(", "(", title.strip())
    # Last line repeats the temperature headers rather than containing a point.
    summary = [float(s.strip().removesuffix("K")) for s in lines.pop().split(";")]
    groups = {}
    for line in map(str.strip, lines):
        if not line:
            continue
        if line.endswith("K"):
            temperature = float(line[:-1])
            if temperature in groups:
                raise ValueError(f"{path}: repeated temperature {temperature}")
            groups[temperature] = []
        else:
            x, g = map(float, line.split(";"))
            if not (0 <= x <= 1 and math.isfinite(g)):
                raise ValueError(f"{path}: invalid measurement {line}")
            groups[temperature].append((1 - x if path.stem in FIRST_COMPONENT else x, g))
    # res6's footer omits its measured 318.15 K block. Use all data blocks.
    if not set(summary).issubset(groups):
        raise ValueError(f"{path}: missing temperature block")
    return system, groups


def main():
    with (DATA / "reference.csv").open(encoding="utf-8") as source:
        original = list(csv.DictReader(source))
    changes = []
    measurements = {}
    for path in sorted((SITE / "docs/extracted_data").glob("res*.csv")):
        system, groups = read_series(path)
        measurements[system] = groups
        for temperature, points in groups.items():
            old_name = system.replace("2-Methyl-1-propanol(A)", "2-Methyl-2-propanol(A)") if path.stem == "res5" else system
            candidates = [r for r in original if r["System"] == old_name and float(r["Temperature"]) == temperature]
            if path.stem in {"res5", "res6"}:
                candidates = [r for r in candidates if (float(r["A12"]) in MISLABELLED_A12) == (path.stem == "res5")]
            old, = candidates
            x, g = zip(*points)
            if len({v for v in x if 0 < v < 1}) < 2:
                raise ValueError(f"{path}: underdetermined isotherm at {temperature}")
            a12, a21 = least_squares(x, g, temperature)
            _, metrics = evaluate(a12, a21, x, g, temperature)
            changes.append(dict(source=path.name, n=len(x), temperature=temperature, old_system=old_name,
                                old_a12=old["A12"], old_a21=old["A21"], old_abs_error=old["OA"],
                                old_rel_error=old["AA"], system=system, a12=a12, a21=a21,
                                abs_error=metrics["mean_abs"], rel_error=metrics["mean_rel"]))
    if len(changes) != 59:
        raise ValueError("Expected 59 isotherms for the 0024 migration snapshot")
    with (DATA / "energy_refit_0024.csv").open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, changes[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(changes)
    (DATA / "reference_points.json").write_text(
        json.dumps(measurements, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
