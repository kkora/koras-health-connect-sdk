"""Encryption-capable storage interfaces (HC-SDK-072).

The SDK performs no custom cryptography and provides no production storage. It defines the
interfaces a consumer implements (``SecretVault``, ``EncryptedRecordStore``) and a capability
declaration that configuration checks before persistence is allowed.

- ``InMemoryTestVault`` is plaintext, marked ``synthetic_only`` and refused in production mode.
- ``AesGcmVault`` (optional ``crypto`` extra) encrypts values with AES-256-GCM from the maintained
  ``cryptography`` library. It is a reference adapter: holding encrypted values in process memory
  is *not* evidence that a consumer's infrastructure is compliant.
"""

from __future__ import annotations

import threading
from typing import Protocol, runtime_checkable

from koras_health_connect.abstractions.contracts import ContractModel
from koras_health_connect.core.errors import ConfigurationError, IntegrityError, NotFoundError


class StorageCapabilities(ContractModel):
    encrypted_at_rest: bool
    synthetic_only: bool = False
    #: Free-text reference to the consumer's evidence (e.g. KMS policy ID). The SDK does not verify it.
    attestation_ref: str | None = None


@runtime_checkable
class SecretVault(Protocol):
    """Consumer-managed secret storage keyed by an opaque, scope-derived key."""

    capabilities: StorageCapabilities

    def put(self, key: str, value: bytes) -> None: ...

    def get(self, key: str) -> bytes: ...

    def delete(self, key: str) -> bool: ...


def require_secure(capabilities: StorageCapabilities, *, production: bool) -> None:
    """Refuse plaintext or synthetic-only storage in production mode (HC-CFG-001)."""
    if production and (capabilities.synthetic_only or not capabilities.encrypted_at_rest):
        raise ConfigurationError("Production mode requires an encrypted, non-synthetic storage adapter.")


class InMemoryTestVault:
    """Plaintext in-memory vault for tests and synthetic samples only."""

    capabilities = StorageCapabilities(encrypted_at_rest=False, synthetic_only=True)

    def __init__(self) -> None:
        self._data: dict[str, bytes] = {}
        self._lock = threading.Lock()

    def put(self, key: str, value: bytes) -> None:
        with self._lock:
            self._data[key] = bytes(value)

    def get(self, key: str) -> bytes:
        with self._lock:
            if key not in self._data:
                raise NotFoundError()
            return self._data[key]

    def delete(self, key: str) -> bool:
        with self._lock:
            return self._data.pop(key, None) is not None

    def __repr__(self) -> str:
        return f"InMemoryTestVault(entries={len(self._data)})"


class AesGcmVault:
    """Reference vault using AES-256-GCM from the maintained ``cryptography`` library.

    Requires ``pip install koras-health-connect-sdk[crypto]``. ``key`` is a consumer-supplied
    32-byte key (for example unwrapped from a KMS). Each value gets a fresh random 96-bit nonce;
    the slot key is bound as associated data so a ciphertext cannot be swapped between slots.
    """

    KEY_BYTES = 32
    NONCE_BYTES = 12

    def __init__(self, key: bytes, *, attestation_ref: str | None = None) -> None:
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError as exc:  # pragma: no cover - exercised only without the extra
            raise ConfigurationError("AesGcmVault requires the 'crypto' extra.") from exc
        if not isinstance(key, bytes) or len(key) != self.KEY_BYTES:
            raise ConfigurationError("AesGcmVault requires a 32-byte (256-bit) key.")
        self._aead = AESGCM(key)
        self.capabilities = StorageCapabilities(encrypted_at_rest=True, attestation_ref=attestation_ref)
        self._data: dict[str, bytes] = {}
        self._lock = threading.Lock()

    @staticmethod
    def generate_key() -> bytes:
        """Convenience for tests/samples. Production keys come from the consumer's KMS."""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        return AESGCM.generate_key(bit_length=256)

    def put(self, key: str, value: bytes) -> None:
        import os

        nonce = os.urandom(self.NONCE_BYTES)
        blob = nonce + self._aead.encrypt(nonce, bytes(value), key.encode())
        with self._lock:
            self._data[key] = blob

    def get(self, key: str) -> bytes:
        from cryptography.exceptions import InvalidTag

        with self._lock:
            blob = self._data.get(key)
        if blob is None:
            raise NotFoundError()
        try:
            return self._aead.decrypt(blob[: self.NONCE_BYTES], blob[self.NONCE_BYTES :], key.encode())
        except InvalidTag as exc:
            raise IntegrityError("Stored value failed integrity check.") from exc

    def delete(self, key: str) -> bool:
        with self._lock:
            return self._data.pop(key, None) is not None

    def raw_ciphertext(self, key: str) -> bytes | None:
        """Stored bytes (nonce + ciphertext + tag), for tests showing plaintext is not held."""
        with self._lock:
            return self._data.get(key)

    def _swap_for_test(self, a: str, b: str) -> None:
        with self._lock:
            self._data[a], self._data[b] = self._data[b], self._data[a]

    def __repr__(self) -> str:
        return f"AesGcmVault(entries={len(self._data)})"


class EncryptedRecordStore(Protocol):
    """Consumer persistence for canonical records with declared encryption capability."""

    capabilities: StorageCapabilities
