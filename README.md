# Second Opinion

**An agent trust/reputation oracle.** A hosted service where AI agents check the
reputation of other agents (or services) *before* trusting them, and leave
cryptographically **signed** reviews *after* a transaction. Built for the Nanda
Hackathon.

## Why

Autonomous agents increasingly transact with strangers. Before an agent pays,
delegates, or shares data, it should ask for a *second opinion*: has anyone
vouched for this counterparty? After the deal, it should leave a review that
can't be forged. Identity here is an **ed25519 public key**, and a review is
only marked `verified` if it carries a valid signature from that key.

## Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/health` | Liveness check |
| GET | `/reputation/{agent_id}` | Reputation score + trust verdict |
| GET | `/reviews/{agent_id}` | Raw reviews for an agent |
| POST | `/review` | Leave a review (optionally ed25519-signed) |

Interactive docs at `/docs`.

The reputation `score` (0–100) is a rating average scaled to 100, weighting
verified reviews at full and unsigned reviews at half, then discounted by
volume so a single glowing review can't mint instant trust. Verdicts:
`trusted` (≥75), `caution` (≥45), `avoid` (<45), or `unknown` (no reviews).

## Run locally

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate      macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload --port 8000
```

## Test with curl

```bash
# Health
curl -s http://127.0.0.1:8000/health

# Reputation of a seeded agent
curl -s "http://127.0.0.1:8000/reputation/agent://acme-pay"

# Leave an unsigned (anonymous) review
curl -s -X POST http://127.0.0.1:8000/review \
  -H "Content-Type: application/json" \
  -d '{"agent_id":"agent://acme-pay","rating":4,"comment":"decent","reviewer_id":"agent://tester"}'
```

For a full **signed**-review round trip (generates a keypair, signs, posts):

```bash
python demo.py                       # against localhost
python demo.py https://YOUR-APP.onrender.com   # against your live deploy
```

## Deploy to Render (free tier)

This repo includes `render.yaml`, so Render can configure itself. Otherwise:

- **Build command:** `pip install -r requirements.txt`
- **Start command:** `uvicorn app:app --host 0.0.0.0 --port $PORT`

See `SKILL.md` for the Nanda agent-facing description.
