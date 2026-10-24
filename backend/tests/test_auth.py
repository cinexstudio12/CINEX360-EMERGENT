"""Backend tests for Cinex360 /api/auth endpoints."""
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001').rstrip('/')
PASSWORD = "correct-horse-battery"


def new_email():
    return f"test_{uuid.uuid4().hex[:12]}@example.com"


def signup(s, email, password=PASSWORD):
    return s.post(f"{BASE_URL}/api/auth/signup", json={
        "full_name": "TEST_Owner",
        "email": email,
        "password": password,
        "business_name": "TEST_Kitchen",
    })


class TestAuth:
    def test_signup_signs_in(self):
        s = requests.Session()
        email = new_email()
        r = signup(s, email)
        assert r.status_code == 201, r.text
        d = r.json()
        assert d["email"] == email
        assert d["role"] == "owner"
        assert d["business"]["name"] == "TEST_Kitchen"
        assert "password_hash" not in d
        assert "cnx_session" in s.cookies

        me = s.get(f"{BASE_URL}/api/auth/me")
        assert me.status_code == 200
        assert me.json()["id"] == d["id"]

    def test_signup_duplicate_email_case_insensitive(self):
        email = new_email()
        assert signup(requests.Session(), email).status_code == 201
        r = signup(requests.Session(), email.upper())
        assert r.status_code == 409

    def test_signup_short_password(self):
        r = signup(requests.Session(), new_email(), password="short")
        assert r.status_code == 422

    def test_login_logout_flow(self):
        email = new_email()
        assert signup(requests.Session(), email).status_code == 201

        s = requests.Session()
        r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email.upper(), "password": PASSWORD})
        assert r.status_code == 200, r.text
        assert r.json()["email"] == email
        assert s.get(f"{BASE_URL}/api/auth/me").status_code == 200

        assert s.post(f"{BASE_URL}/api/auth/logout").status_code == 204
        assert s.get(f"{BASE_URL}/api/auth/me").status_code == 401

    def test_login_wrong_password(self):
        email = new_email()
        assert signup(requests.Session(), email).status_code == 201
        r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": "wrong-password"})
        assert r.status_code == 401

    def test_login_unknown_email(self):
        r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": new_email(), "password": PASSWORD})
        assert r.status_code == 401

    def test_me_without_session(self):
        assert requests.get(f"{BASE_URL}/api/auth/me").status_code == 401

    def test_me_with_forged_token(self):
        r = requests.get(f"{BASE_URL}/api/auth/me", cookies={"cnx_session": "not.a.jwt"})
        assert r.status_code == 401
