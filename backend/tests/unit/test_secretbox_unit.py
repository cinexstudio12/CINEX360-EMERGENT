"""Unit tests: encryption of stored connected-account secrets."""
import pytest

import secretbox


def test_round_trip_and_prefix(monkeypatch):
    monkeypatch.setenv("SECRETS_KEY", "k1")
    sealed = secretbox.seal("EAAA-token")
    assert sealed.startswith("enc:v1:") and "EAAA" not in sealed
    assert secretbox.unseal(sealed) == "EAAA-token"
    assert secretbox.seal(sealed) == sealed  # not encrypted twice
    assert secretbox.seal("") == "" and secretbox.seal(None) is None and secretbox.unseal(None) is None


def test_plain_values_are_read_as_they_are(monkeypatch):
    monkeypatch.setenv("SECRETS_KEY", "k1")
    assert secretbox.unseal("old-plain-password") == "old-plain-password"


def test_rotation_and_wrong_key(monkeypatch):
    monkeypatch.setenv("SECRETS_KEY", "old")
    sealed = secretbox.seal("pw")
    monkeypatch.setenv("SECRETS_KEY", "new,old")
    assert secretbox.unseal(sealed) == "pw"
    resealed = secretbox.reseal(sealed)
    monkeypatch.setenv("SECRETS_KEY", "new")
    assert secretbox.unseal(resealed) == "pw"
    with pytest.raises(secretbox.SecretError):
        secretbox.unseal(sealed)


def test_production_needs_a_key(monkeypatch):
    monkeypatch.delenv("SECRETS_KEY", raising=False)
    monkeypatch.setenv("COOKIE_SECURE", "true")
    with pytest.raises(secretbox.SecretError):
        secretbox.check_configured()
    monkeypatch.setenv("COOKIE_SECURE", "false")
    secretbox.check_configured()  # local: derived from JWT_SECRET
