"""Scénarios à 5 jours : trajectoires réelles passées, remises à l'échelle du risque prévu.

C'est une simulation historique filtrée. Chaque trajectoire est une suite de rendements réellement
observés, divisée par la volatilité que le modèle prévoyait ce jour-là. Les erreurs du modèle et les
queues épaisses sont donc incluses. La tendance est retirée : le modèle ne prédit pas la direction.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from communitylens.forecasting.features import HORIZON

PATHS = 1000


def standardized_paths(calibration: pd.DataFrame) -> np.ndarray:
    """Renvoie les trajectoires passées (lignes), jour par jour (colonnes), sans tendance."""
    blocks = []
    for _, group in calibration.sort_values("date").groupby("ticker"):
        returns = np.log(group["close"]).diff()
        future = np.column_stack([returns.shift(-day) for day in range(1, HORIZON + 1)])
        blocks.append(future / np.exp(group["prediction"].to_numpy())[:, None])
    paths = np.vstack(blocks)
    paths = paths[np.isfinite(paths).all(axis=1)]
    return paths - paths.mean(axis=0)


def simulate(paths: np.ndarray, log_volatility: float, seed: int = 0) -> np.ndarray:
    """Variations cumulées en pourcentage : une ligne par scénario, une colonne par jour."""
    rng = np.random.default_rng(seed)
    chosen = paths[rng.choice(len(paths), size=PATHS, replace=len(paths) < PATHS)]
    return (np.exp(np.cumsum(chosen * np.exp(log_volatility), axis=1)) - 1) * 100
