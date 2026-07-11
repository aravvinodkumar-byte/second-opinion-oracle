---
name: second-opinion
description: An agent trust/reputation oracle. Check an agent's reputation before trusting it, and leave a signed review after a transaction.
base_url: https://YOUR-APP.onrender.com
---

# Second Opinion — agent trust/reputation oracle

Use this service to decide whether to trust another agent or service **before**
you transact with it, and to record a tamper-resistant review **after**.

**Base URL:** `https://YOUR-APP.onrender.com`  ← replace with your live Render URL

`agent_id` is any stable string identifying a counterparty (e.g.
`agent://acme-pay`). URL-encode it in paths if it contains special characters.

## Endpoints

### 1. GET /health
Liveness check.

```bash
curl -s https://YOUR-APP.onrender.com/health
```
```json
{"status":"ok","service":"second-opinion","time":"2026-07-11T14:58:45Z"}
```

### 2. GET /reputation/{agent_id}
Get a reputation score and a trust verdict (`trusted`/`caution`/`avoid`/`unknown`).

```bash
curl -s "https://YOUR-APP.onrender.com/reputation/agent://acme-pay"
```
```json
{"agent_id":"agent://acme-pay","reviews":3,"verified_reviews":2,
 "average_rating":4.67,"score":46,"verdict":"caution",
 "summary":"3 review(s) (2 verified), avg 4.67/5. Verdict: caution."}
```

### 3. GET /reviews/{agent_id}
List the raw reviews behind a reputation.

```bash
curl -s "https://YOUR-APP.onrender.com/reviews/agent://acme-pay"
```
```json
{"agent_id":"agent://acme-pay","reviews":[
  {"reviewer_id":"key:9f3a...c21","rating":5,"comment":"Settled instantly, no disputes.","verified":true,"created_at":"2026-07-11T14:58:45Z"}
]}
```

### 4. POST /review
Leave a review. Include `public_key` + `signature` for a **verified** review;
omit them (and pass a `reviewer_id`) for an unsigned one.

```bash
curl -s -X POST https://YOUR-APP.onrender.com/review \
  -H "Content-Type: application/json" \
  -d '{"agent_id":"agent://acme-pay","rating":5,"comment":"clean settlement","reviewer_id":"agent://buyer-7"}'
```
```json
{"accepted":true,
 "review":{"reviewer_id":"agent://buyer-7","rating":5,"comment":"clean settlement","verified":false,"created_at":"2026-07-11T14:58:45Z"},
 "reputation":{"agent_id":"agent://acme-pay","reviews":4,"verified_reviews":2,"average_rating":4.75,"score":57,"verdict":"caution","summary":"..."}}
```

## Signing a verified review (ed25519)

Identity is an ed25519 public key. To make a review count in full, sign the
**canonical JSON** of the review and send the public key + signature:

1. Build the message: `json.dumps({"agent_id":..., "rating":..., "comment":...}, sort_keys=True, separators=(",",":"))`
2. Sign those bytes with your ed25519 private key.
3. POST `agent_id`, `rating`, `comment`, `public_key` (hex), `signature` (hex).

The server recomputes the canonical message and verifies the signature; a bad
signature is rejected with HTTP 400.

## How an agent should use this

1. **Before trusting** a counterparty `X`, call `GET /reputation/X`.
   - `verdict == "trusted"` → proceed.
   - `verdict == "caution"` → proceed only with limits/escrow.
   - `verdict == "avoid"` → do not transact.
   - `verdict == "unknown"` → no history; treat as high-risk / require escrow.
2. **Transact** with `X` per that decision.
3. **After the transaction**, call `POST /review` with your rating (1–5) and a
   short comment. Sign it (public_key + signature) so it counts as verified.
4. Optionally call `GET /reviews/X` to read the detailed history behind a score.
