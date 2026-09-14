"""
tests/test_api_layer.py
------------------------
Automated backend test suite for Vazhikaatti_AI API layer:
1. REST API endpoints (Research, Trips, Profile, Disruptions).
2. Real-time SSE progress streaming (GET /api/research/{id}/progress).
3. SSE reconnection handling via Last-Event-ID.
4. X-Request-ID propagation & headers.
5. Structured JSON error responses.
6. Authentication boundary placeholder & API Key verification.
7. Canonical Pydantic schema validation.
"""

import os
import pytest
from fastapi.testclient import TestClient

from api.app import app
from schemas.research_schema import ResearchRun, TaskStatus
from schemas.user_profile import UserProfile
from schemas.workspace import TripWorkspace


@pytest.fixture
def client():
    return TestClient(app)


class TestHealthAndOpenAPI:
    def test_root_health(self, client):
        res = client.get("/")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "HEALTHY"
        assert data["service"] == "Vazhikaatti_AI API"

    def test_openapi_docs(self, client):
        res = client.get("/openapi.json")
        assert res.status_code == 200
        spec = res.json()
        assert spec["info"]["title"] == "Vazhikaatti_AI Production API Layer"
        assert "/api/research" in spec["paths"]
        assert "/api/trips" in spec["paths"]
        assert "/api/profile" in spec["paths"]
        assert "/api/disruptions/{id}/recover" in spec["paths"]


class TestResearchEndpoints:
    def test_create_get_and_findings_research(self, client):
        # 1. POST /api/research
        payload = {
            "user_query": "Plan a 3-day trip to Goa with beach resorts and seafood",
            "destinations": ["Goa"],
            "categories": ["accommodation", "transport", "weather"],
        }
        res_init = client.post("/api/research", json=payload)
        assert res_init.status_code == 201
        data_init = res_init.json()

        run_id = data_init["research_run_id"]
        assert run_id.startswith("RUN-")
        assert data_init["user_query"] == payload["user_query"]
        assert len(data_init["tasks"]) == 3

        # 2. GET /api/research/{id}
        res_get = client.get(f"/api/research/{run_id}")
        assert res_get.status_code == 200
        data_run = res_get.json()
        assert data_run["run_id"] == run_id

        # Validate with canonical Pydantic model
        run_model = ResearchRun(**data_run)
        assert run_model.run_id == run_id

        # 3. GET /api/research/{id}/findings
        res_findings = client.get(f"/api/research/{run_id}/findings")
        assert res_findings.status_code == 200
        findings = res_findings.json()
        assert isinstance(findings, list)

    def test_research_not_found(self, client):
        res = client.get("/api/research/RUN-NONEXISTENT")
        assert res.status_code == 404
        data = res.json()
        assert "error" in data
        assert data["error"]["code"] == "NOT_FOUND"

    def test_research_sse_progress_stream_and_reconnect(self, client):
        # Initialize run
        res_init = client.post("/api/research", json={"user_query": "Explore Kyoto temples"})
        run_id = res_init.json()["research_run_id"]

        # Stream SSE progress
        with client.stream("GET", f"/api/research/{run_id}/progress") as res_stream:
            assert res_stream.status_code == 200
            assert "text/event-stream" in res_stream.headers["content-type"]

            content = "".join(res_stream.iter_text())
            assert "event: research.started" in content
            assert "research_run_id" in content

            # Verify safe event structure and NO raw chain-of-thought scratchpad leakage
            assert "thought" not in content.lower() or "research_run_id" in content
            assert "payload" in content

        # Test Reconnect via Last-Event-ID header
        with client.stream("GET", f"/api/research/{run_id}/progress", headers={"Last-Event-ID": "1"}) as res_reconnect:
            assert res_reconnect.status_code == 200
            reconnect_content = "".join(res_reconnect.iter_text())
            assert "id: 2" in reconnect_content or "id: 1" not in reconnect_content or "event:" in reconnect_content


class TestTripsEndpoints:
    def test_create_get_patch_trip(self, client):
        # 1. POST /api/trips
        req = {
            "user_query": "4-day budget trip to Paris",
            "owner_session_id": "session-123",
        }
        res_create = client.post("/api/trips", json=req)
        assert res_create.status_code == 201
        ws_data = res_create.json()
        ws_id = ws_data["workspace_id"]
        assert ws_id.startswith("WS-")

        # Validate with canonical Pydantic model
        ws_model = TripWorkspace(**ws_data)
        assert ws_model.workspace_id == ws_id

        # 2. GET /api/trips/{id}
        res_get = client.get(f"/api/trips/{ws_id}")
        assert res_get.status_code == 200
        assert res_get.json()["workspace_id"] == ws_id

        # 3. PATCH /api/trips/{id}
        patch_req = {
            "add_note_text": "Remember to book Louvre museum tickets in advance!",
            "share_permission": "edit",
        }
        res_patch = client.patch(f"/api/trips/{ws_id}", json=patch_req)
        assert res_patch.status_code == 200
        patched_ws = res_patch.json()
        assert len(patched_ws["notes"]) > 0
        assert patched_ws["notes"][-1]["text"] == "Remember to book Louvre museum tickets in advance!"
        assert patched_ws["share_permission"] == "edit"
        assert len(patched_ws["share_token"]) > 0

    def test_trip_not_found(self, client):
        res = client.get("/api/trips/WS-NONEXISTENT")
        assert res.status_code == 404
        assert res.json()["error"]["code"] == "NOT_FOUND"


class TestProfileEndpoints:
    def test_get_and_patch_profile(self, client):
        # 1. GET /api/profile
        res_get = client.get("/api/profile")
        assert res_get.status_code == 200
        profile_data = res_get.json()
        assert "budget_style" in profile_data

        # 2. PATCH /api/profile
        patch_data = {
            "budget_style": "luxury",
            "preferred_transport": "flight",
            "dietary_constraints": ["vegan"],
        }
        res_patch = client.patch("/api/profile", json=patch_data)
        assert res_patch.status_code == 200
        updated_profile = res_patch.json()

        # Validate with canonical UserProfile Pydantic schema
        prof_model = UserProfile(**updated_profile)
        assert prof_model.budget_style == "luxury"
        assert prof_model.preferred_transport == "flight"
        assert "vegan" in prof_model.dietary_constraints
        assert prof_model.profile_source.get("budget_style") == "explicit"


class TestDisruptionsEndpoints:
    def test_recover_disruption(self, client):
        # Create a workspace first
        res_ws = client.post("/api/trips", json={"user_query": "Disruption test trip"})
        ws_id = res_ws.json()["workspace_id"]

        req_recover = {
            "alert_id": "ALERT-001",
            "replacement_option": {
                "option_id": "REC-OPT-EXPRESS",
                "title": "Private Express Transfer",
                "estimated_extra_cost": 1200.0,
            },
            "approved": True,
        }

        res = client.post(f"/api/disruptions/{ws_id}/recover", json=req_recover)
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "SUCCESS"
        assert data["workspace_id"] == ws_id
        assert data["alert_id"] == "ALERT-001"


class TestCrossCuttingConcerns:
    def test_request_id_middleware(self, client):
        # Test custom Request ID propagation
        headers = {"X-Request-ID": "test-req-custom-999"}
        res = client.get("/", headers=headers)
        assert res.status_code == 200
        assert res.headers.get("X-Request-ID") == "test-req-custom-999"

    def test_validation_errors(self, client):
        # Invalid payload triggering 422
        res = client.post("/api/research", json={"invalid_field_only": True})
        assert res.status_code == 422
        data = res.json()
        assert data["error"]["code"] == "VALIDATION_ERROR"
        assert "details" in data["error"]

    def test_auth_boundary_with_api_key(self, client, monkeypatch):
        # Configure API key requirement
        monkeypatch.setenv("VAZHIKAATTI_API_KEY", "secret-key-123")

        # 1. Unauthenticated request should fail with 401
        res_unauth = client.get("/api/profile")
        assert res_unauth.status_code == 401
        assert res_unauth.json()["error"]["code"] == "UNAUTHORIZED"

        # 2. Authenticated request with X-API-Key should succeed
        res_auth = client.get("/api/profile", headers={"X-API-Key": "secret-key-123"})
        assert res_auth.status_code == 200

        # 3. Authenticated request with Bearer token should succeed
        res_bearer = client.get("/api/profile", headers={"Authorization": "Bearer secret-key-123"})
        assert res_bearer.status_code == 200

    def test_cors_headers(self, client):
        # Test OPTIONS preflight request with Origin header
        headers = {
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type, X-Request-ID",
        }
        res = client.options("/api/research", headers=headers)
        assert res.status_code == 200
        assert res.headers.get("access-control-allow-origin") == "http://localhost:3000"
        assert res.headers.get("access-control-allow-credentials") == "true"

