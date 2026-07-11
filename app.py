"""
Second Opinion — an agent trust/reputation oracle.

A hosted service where AI agents check the reputation of other agents (or
services) BEFORE trusting them, and leave cryptographically SIGNED reviews
AFTER a transaction. Built for the Nanda Hackathon.

Design notes
------------
* Identity = an ed25519 public key. A reviewer proves authorship by signing a
  canonical form of their review with the matching private key. This makes
  reviews forgery-resistant: you cannot post a review "as" someone else's key
  without their private key.
* Unsigned (anonymous) reviews are still accepted, but they are marked
  verified=false and count for less toward the reputation score.
* Storage is in-memory with a small seed set so the service is a single file
  with no external database. On Render's free tier the process may sleep and
  reset, so treat stored reviews as ephemeral demo data.
"""

from __future__ import annotations

import json
import statistics
from datetime import datetime, timezone
from typing import Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(
    title="Second Opinion",
    description="An agent trust/reputation oracle. Check an agent's reputation "
    "before trusting it, and leave a signed review after a transaction.",
    version="1.0.0",
)

# reviews[agent_id] -> list of stored review dicts
REVIEWS: dict[str, list[dict]] = {}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical(agent_id: str, rating: int, comment: str) -> bytes:
    """Deterministic bytes a reviewer signs. Must match on client and server."""
    return json.dumps(
        {"agent_id": agent_id, "rating": rating, "comment": comment},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _verify(public_key_hex: str, signature_hex: str, message: bytes) -> bool:
    try:
        pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex))
        pub.verify(bytes.fromhex(signature_hex), message)
        return True
    except (InvalidSignature, ValueError):
        return False


def _seed() -> None:
    """Starter data so the oracle answers something on first boot."""
    for agent_id, reviewer, rating, comment, verified in [
        ("agent://acme-pay", "key:9f3a...c21", 5, "Settled instantly, no disputes.", True),
        ("agent://acme-pay", "key:71bd...0aa", 4, "Reliable, slightly slow to confirm.", True),
        ("agent://acme-pay", "anon", 5, "Ten clean transactions in a row.", False),
        ("agent://sketchy-swap", "key:44e1...9cc", 1, "Took funds, never delivered.", True),
        ("agent://sketchy-swap", "anon", 2, "Had to open a dispute to recover.", False),
    ]:
        REVIEWS.setdefault(agent_id, []).append(
            {
                "reviewer_id": reviewer,
                "rating": rating,
                "comment": comment,
                "verified": verified,
                "created_at": _now(),
            }
        )


_seed()


class ReviewIn(BaseModel):
    agent_id: str = Field(..., description="ID of the agent being reviewed, e.g. 'agent://acme-pay'.")
    rating: int = Field(..., ge=1, le=5, description="Rating from 1 (bad) to 5 (great).")
    comment: str = Field("", max_length=500, description="Optional note about the interaction.")
    reviewer_id: Optional[str] = Field(
        None, description="Reviewer ID for UNSIGNED reviews. Ignored when a public_key is supplied."
    )
    public_key: Optional[str] = Field(
        None, description="Hex ed25519 public key. Supply with `signature` to leave a verified review."
    )
    signature: Optional[str] = Field(
        None, description="Hex ed25519 signature over the canonical review (see /docs)."
    )


def _reputation(agent_id: str) -> dict:
    entries = REVIEWS.get(agent_id, [])
    if not entries:
        return {
            "agent_id": agent_id,
            "reviews": 0,
            "verified_reviews": 0,
            "average_rating": None,
            "score": None,
            "verdict": "unknown",
            "summary": "No reviews on record. No reputation to vouch for — proceed carefully.",
        }

    # Verified reviews carry full weight; unsigned ones count half.
    weights = [1.0 if e["verified"] else 0.5 for e in entries]
    ratings = [e["rating"] for e in entries]
    weighted_avg = sum(r * w for r, w in zip(ratings, weights)) / sum(weights)
    avg = round(statistics.mean(ratings), 2)
    verified = sum(1 for e in entries if e["verified"])

    # Confidence discount so one glowing review can't mint instant trust.
    confidence = min(sum(weights) / 5, 1.0)
    score = round((weighted_avg / 5) * 100 * confidence)

    if score >= 75:
        verdict = "trusted"
    elif score >= 45:
        verdict = "caution"
    else:
        verdict = "avoid"

    return {
        "agent_id": agent_id,
        "reviews": len(entries),
        "verified_reviews": verified,
        "average_rating": avg,
        "score": score,
        "verdict": verdict,
        "summary": f"{len(entries)} review(s) ({verified} verified), avg {avg}/5. Verdict: {verdict}.",
    }


@app.get("/")
def root() -> dict:
    return {
        "service": "Second Opinion",
        "tagline": "An agent trust/reputation oracle.",
        "endpoints": {
            "GET /health": "Liveness check.",
            "GET /reputation/{agent_id}": "Reputation summary + trust verdict for an agent.",
            "GET /reviews/{agent_id}": "Raw reviews for an agent.",
            "POST /review": "Leave a review (optionally ed25519-signed for a verified badge).",
        },
        "docs": "/docs",
    }


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "second-opinion", "time": _now()}


@app.get("/reputation/{agent_id:path}")
def get_reputation(agent_id: str) -> dict:
    return _reputation(agent_id)


@app.get("/reviews/{agent_id:path}")
def get_reviews(agent_id: str) -> dict:
    return {"agent_id": agent_id, "reviews": REVIEWS.get(agent_id, [])}


@app.post("/review", status_code=201)
def post_review(review: ReviewIn) -> dict:
    verified = False
    reviewer_id = review.reviewer_id or "anon"

    if review.public_key or review.signature:
        if not (review.public_key and review.signature):
            raise HTTPException(400, "Both public_key and signature are required for a signed review.")
        message = _canonical(review.agent_id, review.rating, review.comment)
        if not _verify(review.public_key, review.signature, message):
            raise HTTPException(400, "Signature does not verify for the given public_key and review.")
        verified = True
        reviewer_id = "key:" + review.public_key[:12]

    if reviewer_id == review.agent_id:
        raise HTTPException(400, "An agent cannot review itself.")

    entry = {
        "reviewer_id": reviewer_id,
        "rating": review.rating,
        "comment": review.comment,
        "verified": verified,
        "created_at": _now(),
    }
    REVIEWS.setdefault(review.agent_id, []).append(entry)

    return {"accepted": True, "review": entry, "reputation": _reputation(review.agent_id)}
