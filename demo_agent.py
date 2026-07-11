"""
Second Opinion — demo agent.

Simulates how an autonomous agent uses the oracle: it asks for a second opinion
BEFORE transacting, decides based on the verdict, then leaves a SIGNED review
AFTER. Run against local or live:

    python demo_agent.py                                  # http://127.0.0.1:8000
    python demo_agent.py https://second-opinion-oracle.onrender.com
"""

import json
import sys
import urllib.error
import urllib.request

from app import identity

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")


def get(path):
    with urllib.request.urlopen(BASE + path) as r:
        return json.load(r)


def post(path, body):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req) as r:
        return json.load(r)


def decide(verdict: str) -> bool:
    """A simple trust policy an agent might use."""
    return verdict in ("trusted", "caution")


def consider(counterparty: str) -> None:
    print(f"\n=== Considering {counterparty} ===")
    rep = get(f"/reputation/{counterparty}")
    print(f"  second opinion -> verdict={rep['verdict']} score={rep['score']} "
          f"({rep['reviews']} reviews, {rep['verified_reviews']} verified)")

    if not decide(rep["verdict"]):
        print(f"  DECISION: skip {counterparty} (verdict '{rep['verdict']}').")
        return

    print(f"  DECISION: transact with {counterparty}. ...done.")

    # Leave a signed review afterwards.
    private_hex, public_hex = identity.generate_keypair()
    rating, comment = 5, "Transaction completed cleanly via demo agent."
    sig = identity.sign(private_hex, identity.canonical_review(counterparty, rating, comment))
    resp = post("/review", {
        "agent_id": counterparty, "rating": rating, "comment": comment,
        "public_key": public_hex, "signature": sig,
    })
    r = resp["reputation"]
    print(f"  left SIGNED review (verified={resp['review']['verified']}). "
          f"New verdict={r['verdict']} score={r['score']}.")


def main():
    print("Second Opinion demo agent")
    print("Base URL:", BASE)
    print("Health:", get("/health")["status"])

    consider("agent://acme-pay")       # decent reputation -> transact + review
    consider("agent://sketchy-swap")   # bad reputation -> skip
    consider("agent://brand-new")      # unknown -> skip (no history)

    print("\nDemo agent finished.")


if __name__ == "__main__":
    main()
