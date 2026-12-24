"""Secure token storage (HC-SDK-018).

Tokens are held only in a consumer-injected ``SecretVault``. The vault key is an opaque HMAC of the
connection scope, so the vault never sees tenant/subject identifiers and lookups cannot cross
scopes. Production mode refuses plaintext or synthetic-only vaults. Rotation is compare-and-set on a
token version so concurrent refreshes cannot overwrite a newer token. Token values never appear in
``repr``, logs, errors or audit events.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
from datetime import datetime

from pydantic import Field, SecretStr

from koras_health_connect.abstractions.contracts import ContractModel, OperationOutcome, RequestContext
from koras_health_connect.core.errors import ConcurrencyConflictError, IntegrityError, NotFoundError
from koras_health_connect.privacy.audit import AuditAction, AuditLogger
from koras_health_connect.privacy.encryption import SecretVault, require_secure


class ConnectionKey(ContractModel):
    tenant_id: str
    subject_id: str
    source_id: str
    connection_id: str

    @classmethod
    def from_context(cls, ctx: RequestContext) -> ConnectionKey:
        if not ctx.connection_id:
            raise NotFoundError("Context has no connection.")
        return cls(
            tenant_id=ctx.tenant_id, subject_id=ctx.subject_id, source_id=ctx.source_id, connection_id=ctx.connection_id
        )


class TokenSet(ContractModel):
    access_token: SecretStr
    refresh_token: SecretStr | None = None
    token_type: str = "Bearer"  # noqa: S105 - token scheme name, not a credential
    expires_at: datetime | None = None
    scopes: frozenset[str] = frozenset()
    version: int = Field(default=1, ge=1)
    #: Random ID assigned on every put(); rotate() checks it so a rotation prepared against an earlier
    #: authorization can never match (ABA protection across delete + re-authorization).
    generation: str = Field(default_factory=lambda: secrets.token_hex(12))

    def expired(self, now: datetime, margin_seconds: float = 0.0) -> bool:
        return self.expires_at is not None and (self.expires_at - now).total_seconds() <= margin_seconds


class TokenMetadata(ContractModel):
    """Value-free view of a token set, safe for diagnostics."""

    expires_at: datetime | None
    scopes: frozenset[str]
    version: int
    has_refresh_token: bool


class TokenStore:
    def __init__(
        self, vault: SecretVault, *, production: bool, key: bytes | None = None, audit: AuditLogger | None = None
    ) -> None:
        require_secure(vault.capabilities, production=production)
        self._vault = vault
        self._key = key or secrets.token_bytes(32)
        self._audit = audit
        self._lock = threading.RLock()

    def _slot(self, key: ConnectionKey) -> str:
        return "tok_" + hmac.new(self._key, key.model_dump_json().encode(), hashlib.sha256).hexdigest()

    def _audit_event(self, ctx: RequestContext | None, action: AuditAction) -> None:
        if self._audit is not None and ctx is not None:
            self._audit.record(ctx, action, OperationOutcome.SUCCESS)

    def put(
        self, key: ConnectionKey, tokens: TokenSet, *, ctx: RequestContext | None = None, overwrite: bool = True
    ) -> None:
        """Store a token set. If one exists the version always advances (never resets), so a stale
        ``rotate`` cannot succeed after a re-authorization (no ABA). With ``overwrite=False`` an existing token
        is never replaced (HC-CON-002)."""
        with self._lock:
            current = self.get(key)
            if current is not None and not overwrite:
                raise ConcurrencyConflictError("A token is already stored for this connection.", code="HC-CON-002")
            version = tokens.version if current is None else max(tokens.version, current.version + 1)
            self._write(key, tokens.validated_copy(version=version, generation=secrets.token_hex(12)))
        self._audit_event(ctx, AuditAction.TOKEN_STORED)

    def _write(self, key: ConnectionKey, tokens: TokenSet) -> None:
        blob = json.dumps(
            {
                "a": tokens.access_token.get_secret_value(),
                "r": tokens.refresh_token.get_secret_value() if tokens.refresh_token else None,
                "t": tokens.token_type,
                "e": tokens.expires_at.isoformat() if tokens.expires_at else None,
                "s": sorted(tokens.scopes),
                "v": tokens.version,
                "g": tokens.generation,
            }
        ).encode()
        self._vault.put(self._slot(key), blob)

    def get(self, key: ConnectionKey) -> TokenSet | None:
        with self._lock:
            try:
                blob = self._vault.get(self._slot(key))
            except NotFoundError:
                return None
        try:
            d = json.loads(blob)
            return TokenSet(
                access_token=SecretStr(d["a"]),
                refresh_token=SecretStr(d["r"]) if d["r"] else None,
                token_type=d["t"],
                expires_at=datetime.fromisoformat(d["e"]) if d["e"] else None,
                scopes=frozenset(d["s"]),
                version=int(d["v"]),
                generation=str(d["g"]),
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise IntegrityError("Stored token record is corrupt.") from exc

    def metadata(self, key: ConnectionKey) -> TokenMetadata | None:
        t = self.get(key)
        if t is None:
            return None
        return TokenMetadata(
            expires_at=t.expires_at, scopes=t.scopes, version=t.version, has_refresh_token=t.refresh_token is not None
        )

    def rotate(
        self,
        key: ConnectionKey,
        expected_version: int,
        new: TokenSet,
        *,
        ctx: RequestContext | None = None,
        expected_generation: str | None = None,
    ) -> TokenSet:
        """Replace the token set only if the stored version (and generation, when given) still match."""
        with self._lock:
            current = self.get(key)
            if current is None:
                raise NotFoundError()
            if current.version != expected_version or (
                expected_generation is not None and current.generation != expected_generation
            ):
                raise ConcurrencyConflictError("Token was rotated concurrently.")
            rotated = new.validated_copy(version=expected_version + 1, generation=current.generation)
            self._write(key, rotated)
        self._audit_event(ctx, AuditAction.TOKEN_ROTATED)
        return rotated

    def delete(self, key: ConnectionKey, *, ctx: RequestContext | None = None) -> bool:
        with self._lock:
            removed = self._vault.delete(self._slot(key))
        if removed:
            self._audit_event(ctx, AuditAction.TOKEN_DELETED)
        return removed

    def __repr__(self) -> str:
        return "TokenStore(vault=" + type(self._vault).__name__ + ")"
