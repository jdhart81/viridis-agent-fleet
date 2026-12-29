"""Attestation signer interface (L3).

VERIFY (L1) signs a claim so the issuing server can later confirm it. HmacSigner uses a private
key that never ships with the code. A public-key signer (K3) can replace it behind the same
`Signer` interface without touching the certifier — see HANDOFF_NOTES.md.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from typing import Optional, Protocol


class Signer(Protocol):
    def sign(self, payload: bytes) -> str: ...
    def verify(self, payload: bytes, signature: str) -> bool: ...
    @property
    def key_id(self) -> str: ...


SECRET_ENV = "VIRIDISOS_SIGNING_KEY"            # the key itself, 32+ characters
SECRET_FILE_ENV = "VIRIDISOS_SIGNING_KEY_FILE"  # a private file; created on first use
MIN_SECRET = 32
_process_secret: Optional[bytes] = None


def signing_secret() -> bytes:
    """The signing key: from the environment, else from the private key file, else one random key for this process.

    There is no built-in key. A key in public source would let anyone forge the mark, so without configuration marks
    verify only inside the process that issued them. A configured key that cannot be used is an error, never a fallback.
    """
    global _process_secret
    value = os.environ.get(SECRET_ENV, "")
    if value:
        if len(value) < MIN_SECRET:
            raise ValueError(f"{SECRET_ENV} must have at least {MIN_SECRET} characters")
        return value.encode()
    path = os.environ.get(SECRET_FILE_ENV, "")
    if path:
        try:                                     # O_EXCL: two starting processes cannot each write a key
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "w") as handle:
                handle.write(secrets.token_hex(32))
        with open(path, encoding="ascii") as handle:
            stored = handle.read().strip()
        if len(stored) < MIN_SECRET:
            raise ValueError(f"the key file named by {SECRET_FILE_ENV} holds no usable key")
        return stored.encode()
    if _process_secret is None:
        _process_secret = secrets.token_bytes(32)
    return _process_secret


class HmacSigner:
    """HMAC-SHA256 under a private key. Only a holder of that key (the issuing server) can check a mark, so third
    parties ask it through viridis_verify_mark. key_id is a fingerprint of the key and says nothing about it."""

    def __init__(self, secret: Optional[bytes] = None, key_id: Optional[str] = None):
        self._secret = secret if secret is not None else signing_secret()
        self._key_id = key_id or "hmac-" + hashlib.sha256(b"viridisos-key-id|" + self._secret).hexdigest()[:12]

    @property
    def key_id(self) -> str:
        return self._key_id

    def sign(self, payload: bytes) -> str:
        return hmac.new(self._secret, payload, hashlib.sha256).hexdigest()

    def verify(self, payload: bytes, signature: str) -> bool:
        return hmac.compare_digest(self.sign(payload), signature)
