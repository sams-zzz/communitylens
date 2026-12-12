"""Vérifie les probabilités affichées : fréquence annoncée et fréquence observée, sur le passé."""

from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

from communitylens.forecasting.features import FEATURES, HORIZON, build_panel
from communitylens.forecasting.model import VolatilityModel
from communitylens.forecasting.pipeline import CALIBRATION_DAYS, RETRAIN_DAYS
from communitylens.forecasting.scenarios import standardized_paths

MIN_TRAIN_DAYS = 504
LIMITS = (2.0, 3.0, 5.0, 8.0)
BINS = [0, 2, 5, 10, 20, 35, 100]


def walk_forward(panel: pd.DataFrame) -> pd.DataFrame:
    """Prévoit chaque mois avec un modèle entraîné uniquement sur le passé."""
    dates = np.sort(panel["date"].unique())
    labelled = panel.dropna(subset=["target"])
    parts = []
    for begin in range(MIN_TRAIN_DAYS, dates.size, RETRAIN_DAYS):
        train = labelled[labelled["date"] <= dates[begin - HORIZON - 1]]
        model = VolatilityModel.fit(train[FEATURES].to_numpy(), train["target"].to_numpy())
        stop = dates[min(begin + RETRAIN_DAYS, dates.size) - 1]
        test = panel[panel["date"].between(dates[begin], stop)].copy()
        test["prediction"] = model.predict(test[FEATURES].to_numpy())
        parts.append(test)
    return pd.concat(parts, ignore_index=True)


def predicted_and_observed(out: pd.DataFrame) -> pd.DataFrame:
    """Pour chaque date et chaque limite, probabilité annoncée et résultat réel."""
    dates = np.sort(out["date"].unique())
    grouped = out.sort_values("date").groupby("ticker")["close"]
    log_close = np.log(out["close"])
    future = np.column_stack(
        [
            np.log(grouped.shift(-day)).reindex(out.index) - log_close
            for day in range(1, HORIZON + 1)
        ]
    )
    worst = future.min(axis=1)
    rows = []
    for begin in range(CALIBRATION_DAYS + HORIZON, dates.size, RETRAIN_DAYS):
        # La fenêtre s'arrête avant le bloc testé : ses trajectoires sont déjà observées.
        window = out[out["date"].between(dates[begin - CALIBRATION_DAYS - HORIZON], dates[begin])]
        drops = -np.cumsum(standardized_paths(window), axis=1).min(axis=1)
        drops = np.sort(drops)
        stop = dates[min(begin + RETRAIN_DAYS, dates.size) - 1]
        mask = (
            (out["date"] > dates[begin]) & (out["date"] <= stop) & np.isfinite(future).all(axis=1)
        )
        volatility = np.exp(out.loc[mask, "prediction"].to_numpy())
        for limit in LIMITS:
            level = -np.log(1 - limit / 100)
            probability = 1 - np.searchsorted(drops, level / volatility) / drops.size
            rows.append(
                pd.DataFrame(
                    {"limit": limit, "announced": probability, "hit": worst[mask] <= -level}
                )
            )
    return pd.concat(rows, ignore_index=True)


def main() -> None:
    """Écrit le rapport de calibration."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prices", help="Fichier Parquet au format long")
    parser.add_argument("--output", default="results/scenario_calibration.json")
    args = parser.parse_args()
    table = predicted_and_observed(walk_forward(build_panel(pd.read_parquet(args.prices))))

    def summary(group: pd.DataFrame) -> dict:
        return {
            "points": int(len(group)),
            "announced_pct": round(float(group["announced"].mean()) * 100, 1),
            "observed_pct": round(float(group["hit"].mean()) * 100, 1),
        }

    bins = pd.cut(table["announced"] * 100, BINS, include_lowest=True)
    report = {
        "by_limit_pct": {str(k): summary(g) for k, g in table.groupby("limit")},
        "by_announced_probability": {
            f"{max(k.left, 0):.0f}-{k.right:.0f} %": summary(g)
            for k, g in table.groupby(bins, observed=True)
        },
    }
    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
