import json

import numpy as np
import pytest
import requests
from fastapi.testclient import TestClient

from communitylens.alerts import AlertService, DiscordNotifier, TooManyAlerts, message
from communitylens.api.main import RateLimiter, create_app
from communitylens.config import Settings
from communitylens.domain.tickers import mentions
from communitylens.forecasting.pipeline import run_forecast
from communitylens.forecasting.risk import breach_probability_pct
from communitylens.llm.clients import (
    AzureOpenAIClient,
    DemoClient,
    LLMError,
    LLMResult,
    build_llm_client,
)
from communitylens.services import AnalysisService, build_services


class Discord:
    def __init__(self, works=True):
        self.works, self.sent = works, []

    def send(self, text):
        self.sent.append(text)
        return self.works


@pytest.fixture(name="services")
def services_fixture(tmp_path, forecast):
    services = build_services(Settings(data_dir=str(tmp_path)))
    services.repository.put_forecast(forecast)
    services.store.put_json("serving/scenarios/AAPL.json", [[-1.0, -6.0], [1.0, 2.0]])
    services.alerts = AlertService(services.store, services.repository, Discord())
    return services


def test_breach_uses_the_path_and_the_loss_already_taken():
    paths = [[-6.0, 3.0], [1.0, 2.0], [-1.0, -2.0], [0.0, 0.0]]
    assert breach_probability_pct(paths, 5) == 25.0
    assert breach_probability_pct(paths, 5, change_pct=-4) == 50.0
    assert breach_probability_pct(paths, 5, change_pct=-5) == 100.0 - 25.0


def test_scenarios_have_no_trend_and_follow_the_forecast(prices):
    run = run_forecast(prices)
    for item in run.forecasts:
        assert item.from_high_1y_pct <= 0 and item.change_1m_pct is not None
        paths = np.array(run.scenarios[item.ticker])
        assert paths.shape == (1000, 5)
        expected = item.volatility_pct * np.sqrt(5 / 252)
        assert 0.8 * expected < paths[:, -1].std() < 1.8 * expected
        assert abs(paths[:, -1].mean()) < 0.2 * expected


@pytest.mark.parametrize(
    "ticker,text,expected",
    [
        ("BA", "No innovation is being starved", False),
        ("BA", "Boeing stock falls", True),
        ("NKE", "I like this stock", False),
        ("V", "He needs a visa", False),
        ("V", "$V is cheap", True),
        ("INTC", "good intel on stocks", False),
        ("AAPL", "AAPL up", True),
    ],
)
def test_mentions(ticker, text, expected):
    assert mentions(ticker, text) is expected


def test_alert_is_confirmed_then_only_sent_on_change(services, forecast):
    alert, notified = services.alerts.create("AAPL", 5, 60)
    assert notified and alert.state == "calme" and alert.probability_pct == 50.0
    assert services.alerts.refresh() == 0
    services.repository.put_forecast(forecast.model_copy(update={"last_close": 150.0}))
    assert services.alerts.refresh() == 1
    assert services.alerts.refresh() == 0
    assert "a franchi" in services.alerts._notifier.sent[-1]


def test_failed_notification_is_retried(services, forecast):
    services.alerts.create("AAPL", 5, 60)
    services.repository.put_forecast(forecast.model_copy(update={"last_close": 150.0}))
    services.alerts._notifier.works = False
    assert services.alerts.refresh() == 0
    services.alerts._notifier.works = True
    assert services.alerts.refresh() == 1


def test_alert_limit_and_message(services, monkeypatch):
    alert, _ = services.alerts.create("AAPL", 5, 10)
    assert alert.state == "risque" and "pas un conseil" in message(alert)
    monkeypatch.setattr("communitylens.alerts.MAX_ALERTS", 1)
    with pytest.raises(TooManyAlerts):
        services.alerts.create("AAPL", 5, 10)


def test_alert_api(services):
    client = TestClient(create_app(services))
    body = {"ticker": "AAPL", "limit_pct": 5, "trigger_pct": 10}
    created = client.post("/v1/alerts", json=body)
    assert created.status_code == 201 and created.json()["notified"]
    url = f"/v1/alerts/{created.json()['id']}"
    assert client.delete(url).status_code == 204
    assert client.delete(url).status_code == 404
    assert client.post("/v1/alerts", json={**body, "ticker": "ZZZ"}).status_code == 404
    assert client.post("/v1/alerts", json={**body, "limit_pct": 0}).status_code == 422
    assert client.get("/v1/tickers/AAPL/scenarios").json()[0] == [-1.0, -6.0]
    assert client.get("/v1/tickers/ZZZ/scenarios").status_code == 404


def test_rate_limiter():
    limiter = RateLimiter(limit=2)
    assert [limiter.allow() for _ in range(3)] == [True, True, False]


def test_discord_never_leaks_its_url(caplog):
    class Session:
        def post(self, *_, **__):
            raise requests.ConnectionError("https://discord.com/api/webhooks/secret")

    assert DiscordNotifier("").send("x") is False
    with caplog.at_level("INFO", logger="communitylens"):
        assert DiscordNotifier("https://x", Session()).send("x") is False
    assert "secret" not in caplog.text


def test_cache_ignores_old_fallback_and_other_models(services):
    class Down:
        name, model_id, calls = "azure", "m", 0

        def complete(self, *_):
            self.calls += 1
            raise LLMError("Timeout")

    services.llm = Down()
    service = AnalysisService(services)
    first = service.analyze("AAPL")
    assert service.analyze("AAPL").id == first.id and services.llm.calls == 2
    old = first.model_copy(update={"created_at": "2020-01-01T00:00:00+00:00"})
    services.repository.put_analysis(old)
    service.analyze("AAPL")
    assert services.llm.calls == 4
    services.llm = DemoClient()
    demo = service.analyze("AAPL")
    assert demo.generation.generator == "demo" and service.analyze("AAPL").id == demo.id


def test_azure_request_and_errors(monkeypatch):
    seen = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{"message": {"content": "{}"}}],
                "usage": {"prompt_tokens": 7, "completion_tokens": 3},
            }

    def post(url, json, headers, timeout):  # pylint: disable=redefined-outer-name
        seen.update(url=url, body=json, headers=headers, timeout=timeout)
        return Response()

    class Credential:
        def get_token(self, _):
            return type("Token", (), {"token": "t"})

    monkeypatch.setattr("communitylens.llm.clients.requests.post", post)
    client = AzureOpenAIClient("https://x/", "mini", credential=Credential())
    assert client.complete("s", "u", {"type": "object"}) == LLMResult("{}", 7, 3)
    assert seen["url"] == "https://x/openai/v1/chat/completions"
    assert seen["headers"] == {"Authorization": "Bearer t"}
    assert json.dumps(seen["body"]).count('"strict": true') == 1
    configured = Settings(
        llm_backend="azure", azure_openai_endpoint="https://x", azure_openai_key="k"
    )
    build_llm_client(configured).complete("s", "u", {})
    assert seen["headers"] == {"api-key": "k"}

    def fail(*_, **__):
        raise requests.Timeout("https://x")

    monkeypatch.setattr("communitylens.llm.clients.requests.post", fail)
    with pytest.raises(LLMError, match="^Timeout$"):
        client.complete("s", "u", {})
    with pytest.raises(ValueError):
        AzureOpenAIClient("", "mini")
