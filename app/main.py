"""
Second Opinion — an agent trust/reputation oracle (FastAPI app).

A hosted service where AI agents check the reputation of other agents (or
services) BEFORE trusting them, and leave cryptographically SIGNED reviews
AFTER a transaction. Built for the Nanda Hackathon.

Storage is in-memory with a small seed set so the service needs no external
database. On Render's free tier the process may sleep and reset, so treat
stored reviews as ephemeral demo data.
"""

from __future__ import annotations

import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import identity

app = FastAPI(
    title="Second Opinion",
    description="An agent trust/reputation oracle. Check an agent's reputation "
    "before trusting it, and leave a signed review after a transaction.",
    version="1.0.0",
)

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

# reviews[agent_id] -> list of stored review dicts
REVIEWS: dict[str, list[dict]] = {}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _seed() -> None:
    """Starter data so the oracle answers something on first boot."""
    for agent_id, reviewer, rating, comment, verified in [
        ("agent://acme-pay", "key:9f3a1b2c4d5e", 5, "Settled instantly, no disputes.", True),
        ("agent://acme-pay", "key:71bd0aa33f19", 4, "Reliable, slightly slow to confirm.", True),
        ("agent://acme-pay", "anon", 5, "Ten clean transactions in a row.", False),
        ("agent://sketchy-swap", "key:44e19cc27b80", 1, "Took funds, never delivered.", True),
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


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class ReviewIn(BaseModel):
    agent_id: str = Field(..., description="ID of the agent being reviewed, e.g. 'agent://acme-pay'.")
    rating: int = Field(..., ge=1, le=5, description="Rating from 1 (bad) to 5 (great).")
    comment: str = Field("", max_length=500, description="Optional note about the interaction.")
    reviewer_id: Optional[str] = Field(
        None, description="Reviewer ID for UNSIGNED reviews. Ignored when a public_key is supplied."
    )
    public_key: Optional[str] = Field(
        None, description="Hex ed25519 public key. Supply with `signature` for a verified review."
    )
    signature: Optional[str] = Field(
        None, description="Hex ed25519 signature over the canonical review."
    )


def reputation(agent_id: str) -> dict:
    """Compute a reputation summary and trust verdict for an agent."""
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


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
@app.get("/api")
def api_info() -> dict:
    return {
        "service": "Second Opinion",
        "tagline": "An agent trust/reputation oracle.",
        "endpoints": {
            "GET /health": "Liveness check.",
            "GET /reputation/{agent_id}": "Reputation summary + trust verdict.",
            "GET /reviews/{agent_id}": "Raw reviews for an agent.",
            "POST /review": "Leave a review (optionally ed25519-signed).",
            "POST /keypair": "Generate a throwaway ed25519 identity (demo helper).",
        },
        "docs": "/docs",
    }


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "second-opinion", "time": _now()}


@app.get("/reputation/{agent_id:path}")
def get_reputation(agent_id: str) -> dict:
    return reputation(agent_id)


@app.get("/reviews/{agent_id:path}")
def get_reviews(agent_id: str) -> dict:
    return {"agent_id": agent_id, "reviews": REVIEWS.get(agent_id, [])}


@app.post("/keypair")
def new_keypair() -> dict:
    """Generate a throwaway identity so clients/UI can sign a demo review.

    The private key is returned once and never stored server-side.
    """
    private_hex, public_hex = identity.generate_keypair()
    return {"private_key": private_hex, "public_key": public_hex}


@app.post("/review", status_code=201)
def post_review(review: ReviewIn) -> dict:
    verified = False
    reviewer_id = review.reviewer_id or "anon"

    if review.public_key or review.signature:
        if not (review.public_key and review.signature):
            raise HTTPException(400, "Both public_key and signature are required for a signed review.")
        message = identity.canonical_review(review.agent_id, review.rating, review.comment)
        if not identity.verify(review.public_key, review.signature, message):
            raise HTTPException(400, "Signature does not verify for the given public_key and review.")
        verified = True
        reviewer_id = identity.fingerprint(review.public_key)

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

    return {"accepted": True, "review": entry, "reputation": reputation(review.agent_id)}


# ---------------------------------------------------------------------------
# Web UI (served last so it doesn't shadow the API routes above)
# ---------------------------------------------------------------------------
@app.get("/", include_in_schema=False)
def home():
    index = WEB_DIR / "index.html"
    if index.exists():
        return FileResponse(index)
    return JSONResponse(api_info())


if WEB_DIR.exists():
    app.mount("/web", StaticFiles(directory=WEB_DIR), name="web")
