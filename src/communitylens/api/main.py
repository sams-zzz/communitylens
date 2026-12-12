"""API HTTP : FastAPI sur EC2 ou sur Lambda via le Web Adapter, sans changer le code."""

from __future__ import annotations


import os
import time
from collections import deque

from fastapi import FastAPI, HTTPException, Path
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from communitylens import __version__
from communitylens.alerts import TooManyAlerts
from communitylens.config import Settings
from communitylens.domain.models import Analysis
from communitylens.domain.tickers import company_name
from communitylens.observability import configure_logging
from communitylens.services import AnalysisService, Services, UnknownTicker, build_services

_TICKER = r"^[A-Z][A-Z0-9.\-]{0,9}$"
_ANALYSIS_ID = r"^[0-9a-f]{32}$"


class VoteRequest(BaseModel):
    """Vote anonyme : le jeton est généré dans le navigateur."""

    token: str = Field(pattern=r"^[A-Za-z0-9\-]{8,64}$")
    useful: bool


class AlertRequest(BaseModel):
    """Limite de perte et niveau de risque qui déclenche le message."""

    ticker: str = Field(pattern=_TICKER)
    limit_pct: float = Field(ge=0.5, le=50)
    trigger_pct: float = Field(ge=1, le=90)


class RateLimiter:
    """Limite globale : une création d'alerte publie dans Discord."""

    def __init__(self, limit: int = 10, window: float = 60.0) -> None:
        self._limit, self._window = limit, window
        self._calls: deque[float] = deque()

    def allow(self) -> bool:
        """Dit si un appel de plus est accepté."""
        now = time.monotonic()
        while self._calls and now - self._calls[0] > self._window:
            self._calls.popleft()
        if len(self._calls) >= self._limit:
            return False
        self._calls.append(now)
        return True


def create_app(services: Services) -> FastAPI:
    """Construit l'application à partir de ses dépendances."""
    app = FastAPI(title="CommunityLens", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[services.settings.cors_origin],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type"],
    )
    analyses = AnalysisService(services)
    limiter = RateLimiter()

    @app.get("/health")
    def health() -> dict:
        """Indique que le service répond."""
        return {"status": "ok", "version": __version__}

    @app.get("/v1/tickers")
    def tickers() -> list[dict]:
        """Liste les titres couverts."""
        return [
            {"ticker": ticker, "company": company_name(ticker)}
            for ticker in services.repository.tickers()
        ]

    @app.get("/v1/tickers/{ticker}/analysis")
    def analysis(ticker: str = Path(pattern=_TICKER)) -> Analysis:
        """Renvoie l'analyse du jour pour un titre."""
        try:
            return analyses.analyze(ticker)
        except UnknownTicker as error:
            raise HTTPException(404, f"Le titre {ticker} n'est pas suivi.") from error

    @app.get("/v1/tickers/{ticker}/history")
    def history(ticker: str = Path(pattern=_TICKER)) -> list[dict]:
        """Renvoie prévisions, intervalles et volatilité réalisée des derniers mois."""
        payload = services.store.get_json(f"serving/history/{ticker}.json")
        if payload is None:
            raise HTTPException(404, f"Aucun historique pour {ticker}.")
        return payload

    @app.get("/v1/tickers/{ticker}/scenarios")
    def scenarios(ticker: str = Path(pattern=_TICKER)) -> list[list[float]]:
        """Renvoie les variations simulées, en pourcentage ; le montant reste dans le navigateur."""
        payload = services.store.get_json(f"serving/scenarios/{ticker}.json")
        if payload is None:
            raise HTTPException(404, f"Aucun scénario pour {ticker}.")
        return payload

    @app.post("/v1/alerts", status_code=201)
    def create_alert(request: AlertRequest) -> dict:
        """Crée une alerte et la confirme dans le salon Discord."""
        if not limiter.allow():
            raise HTTPException(429, "Trop de demandes. Réessayez dans une minute.")
        try:
            alert, notified = services.alerts.create(
                request.ticker, request.limit_pct, request.trigger_pct
            )
        except LookupError as error:
            raise HTTPException(404, f"Le titre {request.ticker} n'est pas suivi.") from error
        except TooManyAlerts as error:
            raise HTTPException(409, "Le nombre maximal d'alertes est atteint.") from error
        return {**alert.model_dump(), "notified": notified}

    @app.delete("/v1/alerts/{alert_id}", status_code=204)
    def delete_alert(alert_id: str = Path(pattern=_ANALYSIS_ID)) -> None:
        """Supprime une alerte ; son identifiant n'est connu que de son créateur."""
        if not services.alerts.delete(alert_id):
            raise HTTPException(404, "Cette alerte n'existe pas.")

    @app.get("/v1/analyses/{analysis_id}")
    def shared_analysis(analysis_id: str = Path(pattern=_ANALYSIS_ID)) -> Analysis:
        """Relit une analyse figée, pour le lien de partage."""
        found = services.repository.get_analysis(analysis_id)
        if found is None:
            raise HTTPException(404, "Cette analyse n'existe pas.")
        return found

    @app.get("/v1/analyses/{analysis_id}/votes")
    def votes(analysis_id: str = Path(pattern=_ANALYSIS_ID)) -> dict:
        """Renvoie les totaux de votes."""
        return services.repository.vote_counts(analysis_id)

    @app.post("/v1/analyses/{analysis_id}/votes", status_code=201)
    def vote(request: VoteRequest, analysis_id: str = Path(pattern=_ANALYSIS_ID)) -> dict:
        """Enregistre un vote par jeton et par analyse."""
        if services.repository.get_analysis(analysis_id) is None:
            raise HTTPException(404, "Cette analyse n'existe pas.")
        if not services.repository.add_vote(analysis_id, request.token, request.useful):
            raise HTTPException(409, "Ce navigateur a déjà voté pour cette analyse.")
        return services.repository.vote_counts(analysis_id)

    @app.get("/v1/metrics")
    def metrics() -> dict:
        """Publie les résultats d'évaluation du modèle."""
        payload = services.store.get_json("serving/metrics.json")
        if payload is None:
            raise HTTPException(404, "Aucune évaluation publiée.")
        return payload

    static_dir = os.environ.get("CL_STATIC_DIR")
    if static_dir:
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
    return app


def build_app() -> FastAPI:
    """Fabrique utilisée par uvicorn : `uvicorn --factory communitylens.api.main:build_app`."""
    configure_logging()
    return create_app(build_services(Settings.from_env()))
