"""Probabilité de toucher une limite ; sans pandas, car l'image de l'API ne l'installe pas."""

from __future__ import annotations

import numpy as np


def breach_probability_pct(scenarios: np.ndarray, limit_pct: float, change_pct: float = 0.0):
    """Part des scénarios qui touchent la limite à une clôture, vu la variation déjà subie."""
    values = (1 + change_pct / 100) * (1 + np.asarray(scenarios) / 100)
    return round(float((values.min(axis=1) <= 1 - limit_pct / 100).mean()) * 100, 1)
