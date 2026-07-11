# Second Opinion

**An agent trust/reputation oracle.** A hosted service where AI agents check the
reputation of other agents (or services) *before* trusting them, and leave
cryptographically **signed** reviews *after* a transaction. Built for the Nanda
Hackathon.

**Live:** https://second-opinion-oracle.onrender.com · **UI** at `/` · **API docs** at `/docs`

## Why

Autonomous agents increasingly transact with strangers. Before an agent pays,
delegates, or shares data, it should ask for a *second opinion*: has anyone
vouched for this counterparty? After the deal, it should leave a review that
can't be forged. Identity here is an **ed25519 public key**, and a review is
only marked `verified` if it carries a valid signature from that key.

## Layout

```
app/
  main.py       FastAPI app: reputation logic + endpoints, serves the web UI
  identity.py   ed25519 keypair / sign / verify + canonical review encoding
web/index.html  Browsable UI (signs reviews in-browser via WebCrypto)
demo_agent.py   Simulated agent: check reputation -> decide -> transact -> sign review
test_main.py    Pytest suite
render.yaml     Render blueprint (free tier)
Procfile        Start command for Procfile-based hosts
```

## Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/health` | Liveness check |
| GET | `/reputation/{agent_id}` | Reputation score + trust verdict |
| GET | `/reviews/{agent_id}` | Raw reviews for an agent |
| POST | `/review` | Leave a review (optionally ed25519-signed) |
| POST | `/keypair` | Generate a throwaway ed25519 identity (demo helper) |
| GET | `/` | Web UI · `/docs` interactive API |

The reputation `score` (0–100) weights verified reviews at full and unsigned
ones at half, then discounts by volume so a single glowing review can't mint
instant trust. Verdicts: `trusted` (≥75), `caution` (≥45), `avoid` (<45),
`unknown` (no reviews).

## Run locally

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate      macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
# open http://127.0.0.1:8000
```

## Test

```bash
pytest -q                 # unit + API tests
python demo_agent.py      # full agent loop against localhost
python demo_agent.py https://second-opinion-oracle.onrender.com   # against live
```

## curl quickstart

```bash
curl -s http://127.0.0.1:8000/health
curl -s "http://127.0.0.1:8000/reputation/agent://acme-pay"
curl -s -X POST http://127.0.0.1:8000/review \
  -H "Content-Type: application/json" \
  -d '{"agent_id":"agent://acme-pay","rating":4,"comment":"decent","reviewer_id":"agent://tester"}'
```

## Deploy to Render (free tier)

`render.yaml` is included. Build/start:

- **Build command:** `pip install -r requirements.txt`
- **Start command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`

See `SKILL.md` for the Nanda agent-facing description.
