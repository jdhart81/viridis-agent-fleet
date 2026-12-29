"""U-2/U-3 One envelope, one mark. "Certified by ViridisOS" spans both profiles.

The mark is the only enforceable claim: valid iff the payload passes its profile's standard
validator AND the signature verifies under the shared root. Guard it accordingly.

U-3a An agent-attestation signs whatever event the caller sends, so it carries its own mark, which
says nobody checked the contents, and its signature covers the profile. It can never be relabelled
as a conservation certificate, whose signature covers the bare claim (U-5: Certifier unchanged).

IMPLEMENT ME — see BUILD_SPEC.md §"integration/mark.py".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from runtime.provenance import canonical
from .trust_root import TrustRoot

MARK = "Certified by ViridisOS"
ATTESTATION_MARK = "Signed by ViridisOS, contents not checked"
PROFILES = ("conservation-claim", "agent-attestation")
MARKS = {"conservation-claim": MARK, "agent-attestation": ATTESTATION_MARK}


@dataclass(frozen=True)
class Envelope:
    payload: dict
    profile: str
    root_id: str
    key_id: str
    signature: str
    mark: str = ""


def canonical_bytes(payload: dict) -> bytes:
    """Canonical, signature-stable bytes. Reuse runtime.provenance.canonical."""
    return canonical(payload).encode("utf-8")


def signed_bytes(profile: str, payload: dict) -> bytes:
    """What the signature covers for a profile (U-3a)."""
    if profile == "agent-attestation":
        return canonical_bytes({"viridisos_profile": profile, "payload": payload})
    return canonical_bytes(payload)


def issue_envelope(root: TrustRoot, profile: str, payload: dict) -> Envelope:
    """Sign the payload under `root`, stamp the profile's mark, fill root_id/key_id.
    Raise on unknown profile."""
    if profile not in PROFILES:
        raise ValueError(f"unknown profile: {profile}")

    return Envelope(
        payload=payload,
        profile=profile,
        root_id=root.root_id,
        key_id=root.key_id,
        signature=root.sign(signed_bytes(profile, payload)),
        mark=MARKS[profile],
    )


def verify_mark(root: TrustRoot, env: Envelope, validator: Callable[[dict], bool]) -> bool:
    """True iff env.mark is its profile's mark AND env.root_id == root.root_id AND validator(env.payload)
    AND root.verify(signed_bytes(env.profile, env.payload), env.signature). Never raises — return False
    on any failure."""
    try:
        return bool(
            env.profile in MARKS and env.mark == MARKS[env.profile]
            and env.root_id == root.root_id
            and env.key_id == root.key_id          # key-rotation guard (hardening)
            and validator(env.payload)
            and root.verify(signed_bytes(env.profile, env.payload), env.signature)
        )
    except Exception:
        return False
