"""The hosted API requires the website sign-in. Local mode stays open."""

from fastapi.testclient import TestClient

from app.auth import binding_error
from app.database import startup_migrates
from app.main import app


def test_local_mode_stays_open_and_a_hosted_call_requires_sign_in(monkeypatch) -> None:
    assert startup_migrates("sqlite:///./data/coach.db") is True
    assert startup_migrates("postgresql+psycopg://coach@localhost/trainingcoach") is False
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200

    monkeypatch.setattr("app.auth.service_configured", lambda _settings: True)
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        denied = client.get("/api/coach/dashboard")
        assert denied.status_code == 401
        assert denied.json()["detail"]["code"] == "sign_in_required"


def test_a_coach_may_enter_and_an_athlete_stays_on_their_own_routes(monkeypatch) -> None:
    monkeypatch.setattr("app.auth.service_configured", lambda _settings: True)
    monkeypatch.setattr("app.auth.lookup_account", lambda _settings, _token: {"id": "coach-1", "role": "coach", "email": "coach@example.com"})
    monkeypatch.setattr("app.auth.allowed_athlete_ids", lambda *_args: {4})
    with TestClient(app) as client:
        response = client.get("/api/health", headers={"Authorization": "Bearer signed-in"})
        assert response.status_code == 200
        dashboard = client.get("/api/coach/dashboard", headers={"Authorization": "Bearer signed-in"})
        assert dashboard.status_code != 401
        assert dashboard.status_code != 403
        other_athlete = client.get("/api/athletes/9", headers={"Authorization": "Bearer signed-in"})
        assert other_athlete.status_code == 403

    monkeypatch.setattr("app.auth.lookup_account", lambda _settings, _token: {"id": "athlete-1", "role": "athlete", "email": "runner@example.com"})
    monkeypatch.setattr("app.auth.allowed_athlete_ids", lambda *_args: {4})
    with TestClient(app) as client:
        own = client.get("/api/portal/4/home", headers={"Authorization": "Bearer signed-in"})
        other = client.get("/api/portal/9/home", headers={"Authorization": "Bearer signed-in"})
        coach_page = client.get("/api/coach/dashboard", headers={"Authorization": "Bearer signed-in"})
    assert own.status_code != 403
    assert other.status_code == 403
    assert other.json()["detail"]["code"] == "athlete_scope"
    assert coach_page.status_code == 403


def test_binding_rules() -> None:
    assert binding_error("coach", "/api/garmin/sync", allowed_ids={4}, query_athlete_id=None) is None
    assert binding_error("coach", "/api/athletes/9", allowed_ids={4}, query_athlete_id=None) == "athlete_scope"
    assert binding_error("coach", "/api/coach/review", allowed_ids={4}, query_athlete_id=4) is None
    assert binding_error("athlete", "/api/portal/4/home", allowed_ids={4}, query_athlete_id=None) is None
    assert binding_error("athlete", "/api/coach/review", allowed_ids={4}, query_athlete_id=None) == "athlete_scope"
    assert binding_error("athlete", "/api/portal/join", allowed_ids=set(), query_athlete_id=None) is None
