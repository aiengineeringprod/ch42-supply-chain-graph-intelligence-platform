"""FEATURE_OIDC_JWKS: JWT validation against a JWKS with locally generated RSA keys and a mocked key lookup."""
import time

import jwt
import pytest
from app.core import auth
from app.core.config import Settings
from app.core.errors import Unauthorized
from cryptography.hazmat.primitives.asymmetric import rsa

ISSUER = "https://idp.example.test"
AUDIENCE = "scgip-api"


class _Key:
    def __init__(self, key):
        self.key = key


class _FakeJwks:
    """Stands in for jwt.PyJWKClient: returns the public key for any token."""

    def __init__(self, public_key):
        self.public_key = public_key

    def get_signing_key_from_jwt(self, token):
        return _Key(self.public_key)


@pytest.fixture(scope="module")
def rsa_pair():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private, private.public_key()


@pytest.fixture
def oidc(monkeypatch, rsa_pair):
    import os
    for key in [k for k in os.environ if k.startswith("FEATURE_")]:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(auth, "_jwks_client", lambda url: _FakeJwks(rsa_pair[1]))
    return Settings(auth_mode="oidc", oidc_jwks_url="https://idp.example.test/jwks", jwt_issuer=ISSUER,
                    jwt_audience=AUDIENCE, jwt_secret="x" * 40)


def _claims(**overrides):
    now = int(time.time())
    base = {"iss": ISSUER, "aud": AUDIENCE, "sub": "alice@example.test", "tenant": "t-1", "roles": ["analyst"],
            "iat": now, "exp": now + 300}
    base.update(overrides)
    return base


def _rs256(private, claims, kid="key-1"):
    headers = {"kid": kid} if kid else {}
    return jwt.encode(claims, private, algorithm="RS256", headers=headers)


def test_valid_rs256_token_with_kid_is_accepted_when_flag_on(oidc, rsa_pair, monkeypatch):
    monkeypatch.setenv("FEATURE_OIDC_JWKS", "on")
    claims = auth.decode_token(oidc, _rs256(rsa_pair[0], _claims()))
    assert claims["sub"] == "alice@example.test"


def test_missing_kid_is_refused_when_flag_on_and_accepted_when_off(oidc, rsa_pair, monkeypatch):
    token = _rs256(rsa_pair[0], _claims(), kid=None)
    monkeypatch.setenv("FEATURE_OIDC_JWKS", "on")
    with pytest.raises(Unauthorized):
        auth.decode_token(oidc, token)
    monkeypatch.setenv("FEATURE_OIDC_JWKS", "off")
    assert auth.decode_token(oidc, token)["sub"] == "alice@example.test"


def test_expired_token_refused(oidc, rsa_pair, monkeypatch):
    monkeypatch.setenv("FEATURE_OIDC_JWKS", "on")
    with pytest.raises(Unauthorized):
        auth.decode_token(oidc, _rs256(rsa_pair[0], _claims(exp=int(time.time()) - 60)))


def test_wrong_audience_and_issuer_refused(oidc, rsa_pair, monkeypatch):
    monkeypatch.setenv("FEATURE_OIDC_JWKS", "on")
    with pytest.raises(Unauthorized):
        auth.decode_token(oidc, _rs256(rsa_pair[0], _claims(aud="someone-else")))
    with pytest.raises(Unauthorized):
        auth.decode_token(oidc, _rs256(rsa_pair[0], _claims(iss="https://evil.example")))


def test_hs256_token_cannot_be_verified_with_the_jwks_key(oidc, monkeypatch):
    monkeypatch.setenv("FEATURE_OIDC_JWKS", "on")
    forged = jwt.encode(_claims(), "x" * 40, algorithm="HS256", headers={"kid": "key-1"})
    with pytest.raises(Unauthorized):
        auth.decode_token(oidc, forged)


def test_flag_on_requires_iat_claim(oidc, rsa_pair, monkeypatch):
    monkeypatch.setenv("FEATURE_OIDC_JWKS", "on")
    claims = _claims()
    claims.pop("iat")
    with pytest.raises(Unauthorized):
        auth.decode_token(oidc, _rs256(rsa_pair[0], claims))


def test_key_lookup_failure_is_unauthorized(oidc, rsa_pair, monkeypatch):
    class _Broken:
        def get_signing_key_from_jwt(self, token):
            raise jwt.PyJWKClientError("no matching kid")

    monkeypatch.setattr(auth, "_jwks_client", lambda url: _Broken())
    monkeypatch.setenv("FEATURE_OIDC_JWKS", "on")
    with pytest.raises(Unauthorized):
        auth.decode_token(oidc, _rs256(rsa_pair[0], _claims()))
