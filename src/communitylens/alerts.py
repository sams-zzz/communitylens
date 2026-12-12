"""Alertes de risque : l'utilisateur fixe sa limite, l'outil prévient, la décision reste la sienne.

Aucun montant n'est enregistré : un titre, une limite en pourcentage et un cours de départ.
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone

import requests

from communitylens.domain.models import Alert, Forecast
from communitylens.domain.tickers import company_name
from communitylens.forecasting.risk import breach_probability_pct
from communitylens.observability import log_event
from communitylens.storage.objects import ObjectStore

KEY = "repo/alerts.json"
MAX_ALERTS = 200
_LOCK = threading.Lock()


class TooManyAlerts(RuntimeError):
    """Le nombre maximal d'alertes est atteint."""


class DiscordNotifier:
    """Publie dans un salon Discord ; ne fait rien si aucun webhook n'est configuré."""

    def __init__(self, webhook_url: str, session=None) -> None:
        self._url = webhook_url
        self._session = session or requests.Session()

    def send(self, text: str) -> bool:
        """Envoie un message ; une panne de Discord ne bloque jamais le service."""
        if not self._url:
            return False
        try:
            response = self._session.post(
                self._url, json={"content": text, "allowed_mentions": {"parse": []}}, timeout=10
            )
            response.raise_for_status()
        except requests.RequestException as error:
            # Le message d'erreur contiendrait l'URL secrète : seul le type est journalisé.
            log_event("discord_failure", error=type(error).__name__)
            return False
        return True


def _fr(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


def assess(alert: Alert, forecast: Forecast, scenarios: list[list[float]]) -> Alert:
    """Met à jour le risque et l'état d'une alerte avec la dernière prévision."""
    change = (forecast.last_close / alert.start_close - 1) * 100
    probability = breach_probability_pct(scenarios, alert.limit_pct, change)
    if change <= -alert.limit_pct:
        state = "franchie"
    elif probability >= alert.trigger_pct:
        state = "risque"
    else:
        state = "calme"
    return alert.model_copy(
        update={
            "state": state,
            "change_pct": round(change, 1),
            "probability_pct": probability,
            "as_of": forecast.as_of,
        }
    )


def message(alert: Alert) -> str:
    """Rédige le message par le code, sans LLM et sans conseil."""
    company = company_name(alert.ticker)
    head = {
        "franchie": f"🔴 **{company}** a franchi la limite de -{_fr(alert.limit_pct)} %.",
        "risque": f"🟠 **{company}** : le risque dépasse le seuil choisi.",
        "calme": f"🟢 **{company}** : le risque est sous le seuil choisi.",
    }[alert.state]
    return (
        f"{head}\nVariation depuis la création : {_fr(alert.change_pct)} %. "
        f"Probabilité de toucher la limite de -{_fr(alert.limit_pct)} % d'ici 5 jours de bourse : "
        f"{_fr(alert.probability_pct)} % (seuil : {_fr(alert.trigger_pct)} %).\n"
        f"Données du {alert.as_of}. Estimation statistique, pas un conseil d'investissement."
    )


class AlertService:
    """Crée les alertes et les réévalue après chaque prévision."""

    def __init__(self, store: ObjectStore, repository, notifier: DiscordNotifier) -> None:
        self._store = store
        self._repository = repository
        self._notifier = notifier

    def _load(self) -> list[Alert]:
        return [Alert.model_validate(item) for item in self._store.get_json(KEY) or []]

    def _save(self, alerts: list[Alert]) -> None:
        self._store.put_json(KEY, [alert.model_dump() for alert in alerts])

    def _assess(self, alert: Alert) -> Alert | None:
        forecast = self._repository.latest_forecast(alert.ticker)
        scenarios = self._store.get_json(f"serving/scenarios/{alert.ticker}.json")
        if forecast is None or not scenarios:
            return None
        return assess(alert, forecast, scenarios)

    def create(self, ticker: str, limit_pct: float, trigger_pct: float) -> tuple[Alert, bool]:
        """Enregistre une alerte et confirme dans Discord ; renvoie aussi si l'envoi a réussi."""
        forecast = self._repository.latest_forecast(ticker)
        if forecast is None:
            raise LookupError(ticker)
        alert = self._assess(
            Alert(
                id=uuid.uuid4().hex,
                ticker=ticker,
                limit_pct=limit_pct,
                trigger_pct=trigger_pct,
                start_close=forecast.last_close,
                created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            )
        )
        if alert is None:
            raise LookupError(ticker)
        with _LOCK:
            alerts = self._load()
            if len(alerts) >= MAX_ALERTS:
                raise TooManyAlerts
            self._save(alerts + [alert])
        return alert, self._notifier.send(f"Nouvelle alerte créée.\n{message(alert)}")

    def delete(self, alert_id: str) -> bool:
        """Supprime une alerte ; False si elle n'existe pas."""
        with _LOCK:
            alerts = self._load()
            kept = [alert for alert in alerts if alert.id != alert_id]
            self._save(kept)
        return len(kept) < len(alerts)

    def refresh(self) -> int:
        """Réévalue tout et prévient seulement quand l'état change ; renvoie le nombre d'envois."""
        sent = 0
        with _LOCK:
            updated = []
            for alert in self._load():
                fresh = self._assess(alert) or alert
                if fresh.state != alert.state and not self._notifier.send(message(fresh)):
                    # Envoi raté : l'ancien état est gardé pour réessayer au prochain passage.
                    fresh = alert
                elif fresh.state != alert.state:
                    sent += 1
                updated.append(fresh)
            self._save(updated)
        return sent
