"""
Cryptographic identity for Second Opinion.

An agent's identity is an ed25519 keypair. A review is "verified" only if it
carries a valid signature from the reviewer's public key over a *canonical*
encoding of the review — which makes reviews forgery-resistant: you cannot post
a review as someone else's key without their private key.

The canonical encoding MUST match byte-for-byte on every client (see
`web/index.html` and `demo_agent.py`) and here on the server.
"""

from __future__ import annotations

import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


def generate_keypair() -> tuple[str, str]:
    """Return (private_key_hex, public_key_hex) for a fresh ed25519 identity."""
    sk = Ed25519PrivateKey.generate()
    private_hex = sk.private_bytes_raw().hex()
    public_hex = sk.public_key().public_bytes_raw().hex()
    return private_hex, public_hex


def canonical_review(agent_id: str, rating: int, comment: str) -> bytes:
    """Deterministic bytes that a reviewer signs. Keys sorted, no whitespace.

    ensure_ascii=False so the UTF-8 bytes match a browser's JSON.stringify
    (which never \\u-escapes non-ASCII). Without this, a review whose comment
    contains any non-ASCII character — an em dash, accent, or emoji — would
    sign differently in the browser than on the server and fail to verify.
    """
    return json.dumps(
        {"agent_id": agent_id, "comment": comment, "rating": rating},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def sign(private_key_hex: str, message: bytes) -> str:
    sk = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private_key_hex))
    return sk.sign(message).hex()


def verify(public_key_hex: str, signature_hex: str, message: bytes) -> bool:
    """True iff `signature_hex` is a valid signature of `message` by the key."""
    try:
        pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex))
        pub.verify(bytes.fromhex(signature_hex), message)
        return True
    except (InvalidSignature, ValueError):
        return False


def fingerprint(public_key_hex: str) -> str:
    """A short, human-readable id for a public key."""
    return "key:" + public_key_hex[:12]
