"""Replot a Curvative Parameter export without access to the application."""
import json
from pathlib import Path


def main():
    import matplotlib.pyplot as plt

    directory = Path(__file__).resolve().parent
    data = json.loads((directory / "results.json").read_text(encoding="utf-8"))
    runs = data.get("runs") or [data]
    ds = data["dataset"]
    figure, axis = plt.subplots(figsize=(9, 6), constrained_layout=True)
    for run in runs:
        axis.plot(run["curve"]["x"], run["curve"]["y"], label=run["method"])
    rows = [r for r in runs[0]["rows"] if not r.get("boundary")]
    axis.scatter([r["x2"] for r in rows], [r["gexp"] for r in rows], color="black", label="Experiment")
    axis.set(xlabel="x₂", ylabel="P, kPa" if ds.get("saturation") else "Gᴱ, J/mol",
             title=f'Margules model · {ds["temperature"]} K')
    axis.legend()
    figure.savefig(directory / "fit.svg")


if __name__ == "__main__":
    main()
