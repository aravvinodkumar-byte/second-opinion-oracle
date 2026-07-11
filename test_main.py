"""Tests for Second Opinion. Run: pytest -q"""

from fastapi.testclient import TestClient

from app import identity
from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_unknown_agent_is_unknown():
    r = client.get("/reputation/agent://nobody-here")
    assert r.status_code == 200
    body = r.json()
    assert body["verdict"] == "unknown"
    assert body["reviews"] == 0
    assert body["score"] is None


def test_seeded_agents_have_verdicts():
    assert client.get("/reputation/agent://acme-pay").json()["verdict"] in {"trusted", "caution"}
    assert client.get("/reputation/agent://sketchy-swap").json()["verdict"] == "avoid"


def test_unsigned_review_is_accepted_but_unverified():
    r = client.post("/review", json={
        "agent_id": "agent://unsigned-test", "rating": 4,
        "comment": "ok", "reviewer_id": "agent://tester",
    })
    assert r.status_code == 201
    assert r.json()["review"]["verified"] is False


def test_signed_review_is_verified():
    agent = "agent://signed-test"
    priv, pub = identity.generate_keypair()
    rating, comment = 5, "great"
    sig = identity.sign(priv, identity.canonical_review(agent, rating, comment))
    r = client.post("/review", json={
        "agent_id": agent, "rating": rating, "comment": comment,
        "public_key": pub, "signature": sig,
    })
    assert r.status_code == 201
    assert r.json()["review"]["verified"] is True
    assert r.json()["reputation"]["verified_reviews"] == 1


def test_forged_signature_is_rejected():
    _, pub = identity.generate_keypair()
    r = client.post("/review", json={
        "agent_id": "agent://forge-test", "rating": 5, "comment": "forged",
        "public_key": pub, "signature": "00" * 64,
    })
    assert r.status_code == 400


def test_partial_signature_fields_rejected():
    r = client.post("/review", json={
        "agent_id": "agent://partial", "rating": 5, "comment": "x", "public_key": "aa",
    })
    assert r.status_code == 400


def test_rating_out_of_range_rejected():
    r = client.post("/review", json={
        "agent_id": "agent://range", "rating": 9, "comment": "x", "reviewer_id": "t",
    })
    assert r.status_code == 422


def test_identity_sign_verify_roundtrip():
    priv, pub = identity.generate_keypair()
    msg = identity.canonical_review("agent://x", 3, "hi")
    sig = identity.sign(priv, msg)
    assert identity.verify(pub, sig, msg) is True
    assert identity.verify(pub, sig, b"tampered") is False
