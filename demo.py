"""
Second Opinion demo client.

Generates an ed25519 keypair, checks an agent's reputation, then leaves a
signed review and shows how the score moves. Run against local or live:

    python demo.py                       # http://127.0.0.1:8000
    python demo.py https://your.onrender.com
"""

import json
import sys
import urllib.request

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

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


def canonical(agent_id, rating, comment):
    return json.dumps(
        {"agent_id": agent_id, "rating": rating, "comment": comment},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def main():
    agent = "agent://acme-pay"
    print(f"Base URL: {BASE}\n")

    print("1) Health:", get("/health"))
    print(f"\n2) Reputation of {agent} BEFORE our review:")
    print("  ", get(f"/reputation/{agent}"))

    # Make an identity and sign a review.
    sk = Ed25519PrivateKey.generate()
    pub_hex = sk.public_key().public_bytes_raw().hex()
    rating, comment = 5, "Signed demo review: fast, clean settlement."
    sig_hex = sk.sign(canonical(agent, rating, comment)).hex()

    print("\n3) Posting a SIGNED review...")
    resp = post(
        "/review",
        {"agent_id": agent, "rating": rating, "comment": comment,
         "public_key": pub_hex, "signature": sig_hex},
    )
    print("   accepted:", resp["accepted"], "| verified:", resp["review"]["verified"])

    print(f"\n4) Reputation of {agent} AFTER our review:")
    print("  ", get(f"/reputation/{agent}"))
    print("\nDemo OK.")


if __name__ == "__main__":
    main()
