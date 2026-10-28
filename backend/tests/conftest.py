"""Fixtures for Sprint 1. Each test gets its own JSON data directory."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings


def make_settings(tmp_path) -> Settings:
    return Settings(
        env="local",
        auth_provider="local",
        jwt_secret="test-secret-is-long-enough-for-hmac",
        jwt_expire_hours=24,
        auth_expose_reset_token=True,
        phone_hash_pepper="test-pepper",
        mongo_url="",
        db_name="cinex360",
        data_dir=tmp_path,
        cors_origins=["http://localhost:3000"],
        meta_app_id="",
        meta_app_secret="",
        whatsapp_token="",
        whatsapp_phone_number_id="",
        google_client_id="",
        google_client_secret="",
        pos_api_key="",
        llm_api_key="",
        email_provider="log",
    )


@pytest.fixture
def client(tmp_path):
    app = create_app(make_settings(tmp_path))
    with TestClient(app) as test_client:
        yield test_client


def signup(client, email="owner@example.com", outlet="Harbour Cafe", phone=None):
    body = {
        "name": "Asha",
        "outlet_name": outlet,
        "password": "correct-horse",
        "email": email,
    }
    if phone:
        body["phone"] = phone
    response = client.post("/api/auth/signup", json=body)
    assert response.status_code == 201, response.text
    payload = response.json()
    return payload["token"], payload["account"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}
