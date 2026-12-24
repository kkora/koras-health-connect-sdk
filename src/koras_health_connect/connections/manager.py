"""Connection lifecycle (HC-SDK-017, 019, 020, 021, 023, 024, 025).

- ``AccountMapping`` binds a provider-issued account to a consumer subject and connection, keyed by a
  keyed hash of the account ID (raw provider account IDs are never stored or logged). Email or name
  matching is not supported by design.
- ``ConnectionManager`` keeps independent connections per subject (several providers, no credential
  reuse), reports value-free health, refreshes tokens with per-connection serialization, revokes
  locally (and upstream only with policy permission), and reconnects with a new consent version.
- ``CapabilityResolver`` reports per-category availability from explicit configuration only:
  available / denied / unsupported / unknown. It never polls a provider.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum

from koras_health_connect.abstractions.contracts import (
    ContractModel,
    DataCategory,
    Destination,
    Operation,
    OperationOutcome,
    Purpose,
    RequestContext,
)
from koras_health_connect.authentication.oauth import OAuthClient
from koras_health_connect.authentication.tokens import ConnectionKey, TokenSet, TokenStore
from koras_health_connect.core.client import HealthConnect
from koras_health_connect.core.errors import (
    AuthorizationError,
    ConcurrencyConflictError,
    HealthConnectError,
    NotFoundError,
    ReauthorizationRequiredError,
)
from koras_health_connect.core.registry import AdapterState
from koras_health_connect.privacy.audit import AuditAction
from koras_health_connect.synchronization.retry import RetryPolicy


# --- HC-SDK-025 Provider account mapping -------------------------------------------------------------
class AccountBinding(ContractModel):
    tenant_id: str
    subject_id: str
    source_id: str
    connection_id: str
    account_ref: str  # keyed hash; never the raw provider account ID


class AccountMapping:
    def __init__(self, key: bytes | None = None) -> None:
        self._key = key or secrets.token_bytes(32)
        self._by_account: dict[tuple[str, str, str], AccountBinding] = {}
        self._by_connection: dict[tuple[str, str, str, str], AccountBinding] = {}
        self._lock = threading.Lock()

    def account_ref(self, source_id: str, provider_account_id: str) -> str:
        return (
            "acct_"
            + hmac.new(self._key, f"{source_id}\x1f{provider_account_id}".encode(), hashlib.sha256).hexdigest()[:40]
        )

    def bind(self, ctx: RequestContext, provider_account_id: str) -> AccountBinding:
        if not ctx.connection_id:
            raise AuthorizationError("A connection ID is required to bind an account.")
        if not provider_account_id or len(provider_account_id) > 256:
            raise AuthorizationError("Invalid provider account identifier.")
        ref = self.account_ref(ctx.source_id, provider_account_id)
        binding = AccountBinding(
            tenant_id=ctx.tenant_id,
            subject_id=ctx.subject_id,
            source_id=ctx.source_id,
            connection_id=ctx.connection_id,
            account_ref=ref,
        )
        akey = (ctx.tenant_id, ctx.source_id, ref)
        ckey = (ctx.tenant_id, ctx.subject_id, ctx.source_id, ctx.connection_id)
        with self._lock:
            existing = self._by_account.get(akey)
            if existing is not None and existing != binding:
                # the same provider account cannot belong to two subjects/connections in one tenant
                raise ConcurrencyConflictError("Provider account already mapped.", code="HC-CON-002")
            current = self._by_connection.get(ckey)
            if current is not None and current.account_ref != ref:
                raise AuthorizationError(
                    "Connection is bound to a different provider account.", details={"reason": "account_mismatch"}
                )
            self._by_account[akey] = binding
            self._by_connection[ckey] = binding
        return binding

    def resolve(self, tenant_id: str, source_id: str, provider_account_id: str) -> AccountBinding | None:
        """Look up the consumer subject for an inbound provider event (e.g. a webhook) within one tenant."""
        with self._lock:
            return self._by_account.get((tenant_id, source_id, self.account_ref(source_id, provider_account_id)))

    def resolve_ref(self, tenant_id: str, source_id: str, account_ref: str) -> AccountBinding | None:
        with self._lock:
            return self._by_account.get((tenant_id, source_id, account_ref))

    def unbind(self, ctx: RequestContext) -> str | None:
        return self.unbind_connection(ctx.tenant_id, ctx.subject_id, ctx.source_id, ctx.connection_id or "")

    def unbind_connection(self, tenant_id: str, subject_id: str, source_id: str, connection_id: str) -> str | None:
        """Disable inbound resolution for a connection. Returns the keyed account reference so the caller can
        keep it as a tombstone (a later reconnect must use the same provider account)."""
        with self._lock:
            b = self._by_connection.pop((tenant_id, subject_id, source_id, connection_id), None)
            if b is None:
                return None
            self._by_account.pop((b.tenant_id, b.source_id, b.account_ref), None)
            return b.account_ref


# --- HC-SDK-019/020 Connections and health -----------------------------------------------------------
class ConnectionState(StrEnum):
    PENDING = "pending"
    CONNECTED = "connected"
    EXPIRED = "expired"  # access token expired; refresh possible
    REAUTH_REQUIRED = "reauth_required"
    REVOKED = "revoked"
    UNAVAILABLE = "unavailable"  # source disabled/candidate or last call failed transiently
    UNKNOWN = "unknown"


class Connection(ContractModel):
    connection_id: str
    tenant_id: str
    subject_id: str
    source_id: str
    state: ConnectionState
    consent_grant_id: str | None = None
    consent_version: int | None = None
    created_at: datetime
    updated_at: datetime
    last_error_code: str | None = None
    upstream_revocation: str = "not_requested"
    account_ref: str | None = None  # keyed-hash tombstone kept after revocation


class ConnectionHealth(ContractModel):
    """Value-free diagnostics: no tokens, account IDs or user data."""

    connection_id: str
    source_id: str
    state: ConnectionState
    token_expires_at: datetime | None = None
    has_refresh_token: bool = False
    scopes_granted: int = 0
    last_error_code: str | None = None
    evidence: str  # what the state is based on: "token_metadata", "local_state", "none"


class CapabilityStatus(StrEnum):
    AVAILABLE = "available"
    DENIED = "denied"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"


class CapabilityReport(ContractModel):
    source_id: str
    categories: dict[DataCategory, CapabilityStatus]
    reason: str | None = None


class ConnectionManager:
    def __init__(
        self,
        sdk: HealthConnect,
        tokens: TokenStore,
        accounts: AccountMapping | None = None,
        *,
        retry: RetryPolicy | None = None,
    ) -> None:
        self._sdk = sdk
        self._tokens = tokens
        self.accounts = accounts or AccountMapping()
        self._retry = retry or RetryPolicy(sdk.config.retry)
        self._connections: dict[tuple[str, str, str], Connection] = {}
        self._locks: dict[tuple[str, str, str], threading.Lock] = {}
        self._lock = threading.RLock()
        self._revokers: dict[str, OAuthClient] = {}
        self._digest_key = secrets.token_bytes(32)
        self._issued: dict[tuple[str, str, str], str] = {}  # keyed digests of tokens handed out, never values
        sdk.revocation.on_revoke(self._on_consent_revoked)

    def register_revoker(self, oauth: OAuthClient) -> None:
        """Let consent revocation also ask the provider to revoke credentials (policy permitting)."""
        with self._lock:
            self._revokers[oauth.config.source_id] = oauth

    def _upstream_status(self, ctx: RequestContext, oauth: OAuthClient | None, tokens: TokenSet | None) -> str:
        allowed = (
            self._sdk.engine.credential_revocation_allowed(ctx)
            and ctx.source_id in self._sdk.config.enabled_live_providers
        )
        if not allowed or oauth is None or oauth.config.source_id != ctx.source_id:
            return "denied"
        if oauth.config.revoke_url is None or tokens is None:
            return "denied"
        return self._revoke_upstream(oauth, tokens)

    # -- registry of connections (HC-SDK-019) -------------------------------------------------------------
    def _key(self, ctx: RequestContext) -> tuple[str, str, str]:
        if not ctx.connection_id:
            raise AuthorizationError("A connection ID is required.")
        return (ctx.tenant_id, ctx.subject_id, ctx.connection_id)

    def register(
        self,
        ctx: RequestContext,
        *,
        consent_grant_id: str | None = None,
        consent_version: int | None = None,
        state: ConnectionState = ConnectionState.CONNECTED,
    ) -> Connection:
        key = self._key(ctx)
        now = self._sdk.clock.now()
        with self._lock:
            existing = self._connections.get(key)
            if existing is not None and existing.source_id != ctx.source_id:
                raise ConcurrencyConflictError("Connection ID already used for another source.", code="HC-CON-002")
            if existing is not None:  # including REVOKED: only reconnect() may restore a connection
                raise ConcurrencyConflictError("Connection already exists; use reconnect().", code="HC-CON-002")
            conn = Connection(
                connection_id=ctx.connection_id or "",
                tenant_id=ctx.tenant_id,
                subject_id=ctx.subject_id,
                source_id=ctx.source_id,
                state=state,
                consent_grant_id=consent_grant_id,
                consent_version=consent_version,
                created_at=now,
                updated_at=now,
            )
            self._connections[key] = conn
        self._sdk.audit.record(ctx, AuditAction.CONNECTION_CHANGED, OperationOutcome.SUCCESS)
        return conn

    def get(self, ctx: RequestContext) -> Connection:
        with self._lock:
            conn = self._connections.get(self._key(ctx))
        if conn is None or conn.source_id != ctx.source_id:
            raise NotFoundError()
        return conn

    def list(self, ctx: RequestContext) -> list[Connection]:
        with self._lock:
            return sorted(
                (c for (t, s, _), c in self._connections.items() if (t, s) == (ctx.tenant_id, ctx.subject_id)),
                key=lambda c: c.connection_id,
            )

    def _set(self, ctx: RequestContext, **changes: object) -> Connection:
        key = self._key(ctx)
        with self._lock:
            conn = self.get(ctx)
            conn = conn.validated_copy(updated_at=self._sdk.clock.now(), **changes)
            self._connections[key] = conn
            return conn

    # -- health (HC-SDK-020) ---------------------------------------------------------------------------
    def health(self, ctx: RequestContext) -> ConnectionHealth:
        conn = self.get(ctx)
        entry = self._sdk.registry.entry(ctx.source_id)
        if conn.state in (ConnectionState.REVOKED, ConnectionState.REAUTH_REQUIRED):
            return ConnectionHealth(
                connection_id=conn.connection_id,
                source_id=conn.source_id,
                state=conn.state,
                last_error_code=conn.last_error_code,
                evidence="local_state",
            )
        if entry is None or entry.state is not AdapterState.ENABLED:
            return ConnectionHealth(
                connection_id=conn.connection_id,
                source_id=conn.source_id,
                state=ConnectionState.UNAVAILABLE,
                evidence="local_state",
            )
        meta = self._tokens.metadata(ConnectionKey.from_context(ctx))
        if meta is None:
            return ConnectionHealth(
                connection_id=conn.connection_id,
                source_id=conn.source_id,
                state=ConnectionState.UNKNOWN,
                evidence="none",
            )
        expired = meta.expires_at is not None and meta.expires_at <= self._sdk.clock.now()
        state = ConnectionState.EXPIRED if expired else conn.state
        if conn.last_error_code in ("HC-UNAV-001", "HC-TRN-002", "HC-RATE-001") and not expired:
            state = ConnectionState.UNAVAILABLE
        return ConnectionHealth(
            connection_id=conn.connection_id,
            source_id=conn.source_id,
            state=state,
            token_expires_at=meta.expires_at,
            has_refresh_token=meta.has_refresh_token,
            scopes_granted=len(meta.scopes),
            last_error_code=conn.last_error_code,
            evidence="token_metadata",
        )

    def record_error(self, ctx: RequestContext, error: HealthConnectError) -> Connection:
        if isinstance(error, ReauthorizationRequiredError):
            with self._conn_lock(ctx):
                return self._require_reauth(ctx, error.code)
        return self._set(ctx, last_error_code=error.code)

    def _require_reauth(self, ctx: RequestContext, code: str) -> Connection:
        """Credentials no longer work: drop them (so a new flow fills an empty slot) and require reauthorization.
        A revoked connection stays REVOKED. Caller holds the connection lock."""
        key = ConnectionKey.from_context(ctx)
        try:
            self._tokens.delete(key, ctx=ctx)
        finally:
            with self._lock:
                self._issued.pop(self._key(ctx), None)
            current = self.get(ctx)
            state = (
                ConnectionState.REVOKED if current.state is ConnectionState.REVOKED else ConnectionState.REAUTH_REQUIRED
            )
            conn = self._set(ctx, state=state, last_error_code=code)
        return conn

    # -- token refresh (HC-SDK-017) -------------------------------------------------------------------
    def _conn_lock(self, ctx: RequestContext) -> threading.Lock:
        with self._lock:
            return self._locks.setdefault(self._key(ctx), threading.Lock())

    def access_token(
        self,
        ctx: RequestContext,
        oauth: OAuthClient,
        *,
        margin_seconds: float = 60.0,
        rejected_token: str | None = None,
        rejected_digest: str | None = None,
    ) -> str:
        """Return a valid access token, refreshing at most once concurrently per connection.

        ``rejected_token`` is the token a provider just answered 401 for: it forces a refresh unless another
        caller already replaced it (then the newer token is returned without a second refresh).
        """
        conn = self.get(ctx)
        if conn.state in (ConnectionState.REVOKED, ConnectionState.REAUTH_REQUIRED):
            raise ReauthorizationRequiredError()
        key = ConnectionKey.from_context(ctx)
        with self._conn_lock(ctx):
            # Re-check under the lock: a revoke that completed meanwhile wins even if its token delete failed.
            if self.get(ctx).state in (ConnectionState.REVOKED, ConnectionState.REAUTH_REQUIRED):
                raise ReauthorizationRequiredError()
            current = self._tokens.get(key)
            if current is None:
                raise ReauthorizationRequiredError()
            value = current.access_token.get_secret_value()
            rejected = (rejected_token is not None and hmac.compare_digest(value, rejected_token)) or (
                rejected_digest is not None and hmac.compare_digest(self._token_digest(value), rejected_digest)
            )
            if not rejected and not current.expired(self._sdk.clock.now(), margin_seconds):
                return value  # still valid, or another caller already refreshed
            if current.refresh_token is None:
                self._require_reauth(ctx, "HC-AUTH-004")
                raise ReauthorizationRequiredError()
            try:
                refresh, granted = current.refresh_token, current.scopes
                outcome = self._retry.call(lambda: oauth.refresh_grant(ctx, refresh, granted))
            except ReauthorizationRequiredError:
                self._require_reauth(ctx, "HC-AUTH-004")
                raise
            except HealthConnectError as err:
                self._set(ctx, last_error_code=err.code)
                raise
            if self.get(ctx).state is ConnectionState.REVOKED:
                raise ReauthorizationRequiredError()
            rotated = self._tokens.rotate(
                key, current.version, outcome.value, ctx=ctx, expected_generation=current.generation
            )
            self._set(ctx, state=ConnectionState.CONNECTED, last_error_code=None)
            return rotated.access_token.get_secret_value()

    def _token_digest(self, value: str) -> str:
        return hmac.new(self._digest_key, value.encode(), hashlib.sha256).hexdigest()

    def token_provider(self, oauth: OAuthClient) -> Callable[[RequestContext, bool], str]:
        """A ``CloudProviderAdapter`` token callback: ``force`` (after a 401) refreshes the token last handed out
        for that connection, once, even if it has not reached its expiry time. Only a keyed digest of the
        issued token is remembered, and it is dropped on revocation."""

        seen = threading.local()  # what *this* caller last received, so concurrent 401s refresh only once

        def provide(ctx: RequestContext, force: bool) -> str:
            k = self._key(ctx)
            mine: dict[tuple[str, str, str], str] = getattr(seen, "digests", {})
            last = mine.get(k) if force else None
            token = self.access_token(ctx, oauth, rejected_digest=last)
            digest = self._token_digest(token)
            mine[k] = digest
            seen.digests = mine
            with self._lock:
                self._issued[k] = digest
            return token

        return provide

    # -- revocation (HC-SDK-024) ----------------------------------------------------------------------
    def revoke(self, ctx: RequestContext, *, oauth: OAuthClient | None = None, upstream: bool = False) -> Connection:
        """Disable local access immediately; optionally ask the provider to revoke (policy permitting).
        A failed upstream revocation is recorded and never reported as successful. Serialized with refresh."""
        with self._conn_lock(ctx):
            conn = self.get(ctx)
            key = ConnectionKey.from_context(ctx)
            tokens = self._read_tokens(key) if upstream else None
            try:
                self._tokens.delete(key, ctx=ctx)
            finally:  # a failing token store must never leave the connection usable
                with self._lock:
                    self._issued.pop(self._key(ctx), None)
                account_ref = self.accounts.unbind(ctx) or conn.account_ref
                # Persist the local revocation before any network call so a slow provider cannot delay it.
                conn = self._set(
                    ctx,
                    state=ConnectionState.REVOKED,
                    upstream_revocation="requested" if upstream else "not_requested",
                    account_ref=account_ref,
                )
            if upstream:
                conn = self._set(ctx, upstream_revocation=self._upstream_status(ctx, oauth, tokens))
        self._sdk.audit.record(ctx, AuditAction.CONNECTION_CHANGED, OperationOutcome.SUCCESS)
        return conn

    @staticmethod
    def _revoke_upstream(oauth: OAuthClient, tokens: TokenSet) -> str:
        """Attempt revocation of every credential (refresh token first); 'revoked' only if every request succeeds."""
        assert oauth.config.revoke_url is not None
        targets = []
        if tokens.refresh_token is not None:
            targets.append((tokens.refresh_token.get_secret_value(), "refresh_token"))
        targets.append((tokens.access_token.get_secret_value(), "access_token"))
        failed = False
        for value, hint in targets:
            form = {"token": value, "token_type_hint": hint, "client_id": oauth.config.client_id}
            if oauth.config.client_secret is not None:
                form["client_secret"] = oauth.config.client_secret.get_secret_value()
            try:
                ok = oauth._transport.request("POST", oauth.config.revoke_url, form=form).status in (200, 204)
            except Exception:  # noqa: BLE001 - any failure means "not revoked"
                ok = False
            failed = failed or not ok  # keep going: one failure must not leave the other credential live
        return "failed" if failed else "revoked"

    def _read_tokens(self, key: ConnectionKey) -> TokenSet | None:
        """Best effort: a failing token read must never stop the local revocation that follows it."""
        try:
            return self._tokens.get(key)
        except Exception:  # noqa: BLE001 - revocation proceeds; upstream is then reported as "denied"
            return None

    def _on_consent_revoked(self, tenant_id: str, subject_id: str, source_id: str) -> None:
        """Revoke every matching connection locally first, then (optionally) upstream, then audit.

        Phase 1 never performs network I/O, so no provider latency delays local enforcement for sibling
        connections. Errors are collected per connection and re-raised only after every phase has run.
        """
        with self._lock:
            targets = [
                c
                for c in self._connections.values()
                if (c.tenant_id, c.subject_id, c.source_id) == (tenant_id, subject_id, source_id)
            ]
            revoker = self._revokers.get(source_id)
        errors: list[Exception] = []
        pending: list[tuple[RequestContext, TokenSet]] = []
        contexts: list[RequestContext] = []
        for c in targets:  # phase 1: local revocation only
            ctx = RequestContext(
                tenant_id=c.tenant_id,
                subject_id=c.subject_id,
                source_id=c.source_id,
                connection_id=c.connection_id,
                purpose=Purpose.DELETION,
                destination=Destination.CONSUMER_STORAGE,
            )
            contexts.append(ctx)
            key = ConnectionKey.from_context(ctx)
            ckey = (c.tenant_id, c.subject_id, c.connection_id)
            try:
                with self._lock:
                    lock = self._locks.setdefault(ckey, threading.Lock())
                with lock:  # serialized with refresh so a refresh cannot flip the state back
                    tokens = self._read_tokens(key) if revoker is not None else None
                    with self._lock:
                        self._issued.pop(ckey, None)
                    if tokens is not None:
                        pending.append((ctx, tokens))  # queued first: a failed local delete must not skip upstream
                    try:
                        self._tokens.delete(key)
                    finally:
                        ref = self.accounts.unbind_connection(c.tenant_id, c.subject_id, c.source_id, c.connection_id)
                        with self._lock:
                            current = self._connections[ckey]
                            self._connections[ckey] = current.validated_copy(
                                state=ConnectionState.REVOKED,
                                updated_at=self._sdk.clock.now(),
                                account_ref=ref or current.account_ref,
                                upstream_revocation="requested" if tokens is not None else "not_requested",
                            )
            except Exception as exc:  # noqa: BLE001 - continue revoking the other connections
                errors.append(exc)
        for ctx, tokens in pending:  # phase 2: upstream credential revocation (policy permitting)
            try:
                status = self._upstream_status(ctx, revoker, tokens)
            except Exception as exc:  # noqa: BLE001
                status = "failed"
                errors.append(exc)
            ckey = (ctx.tenant_id, ctx.subject_id, ctx.connection_id or "")
            with self._lock:
                current = self._connections[ckey]
                self._connections[ckey] = current.validated_copy(
                    upstream_revocation=status, updated_at=self._sdk.clock.now()
                )
        for ctx in contexts:  # phase 3: audit; a failing sink is reported but never undoes revocation
            try:
                self._sdk.audit.record(ctx, AuditAction.CONNECTION_CHANGED, OperationOutcome.SUCCESS)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)
        if errors:
            raise errors[0]

    # -- reconnection (HC-SDK-021) --------------------------------------------------------------------
    def reconnect(
        self,
        ctx: RequestContext,
        *,
        new_consent_grant_id: str,
        new_consent_version: int,
        provider_account_id: str,
        key: ConnectionKey,
    ) -> Connection:
        """Complete a reconnect after a fresh OAuth flow (``key`` from ``OAuthClient.complete``).

        The new consent version must be newer than the one last used and the provider account must be the same
        one (compared with the keyed tombstone kept at revocation). Any rejection drops the freshly obtained token
        and leaves the connection denied.
        """
        if key != ConnectionKey.from_context(ctx):
            raise AuthorizationError("Token does not belong to this connection.")
        with self._conn_lock(ctx):
            conn = self.get(ctx)  # read under the lock so a concurrent revoke/refresh cannot race the checks
            try:
                if conn.consent_version is not None and new_consent_version <= conn.consent_version:
                    raise AuthorizationError(
                        "Reconnection requires a newer consent version.", details={"reason": "stale_grant"}
                    )
                ref = self.accounts.account_ref(ctx.source_id, provider_account_id)
                if conn.account_ref is not None and ref != conn.account_ref:
                    raise AuthorizationError(
                        "Connection is bound to a different provider account.", details={"reason": "account_mismatch"}
                    )
                binding = self.accounts.bind(ctx, provider_account_id)
                if self._tokens.get(key) is None:
                    raise ReauthorizationRequiredError()
            except HealthConnectError:
                # Never keep a token obtained for a rejected reconnect. The slot held nothing else: complete()
                # refuses to overwrite, so no previously valid token is lost. A revoked connection stays REVOKED.
                self._require_reauth(ctx, "HC-AUTH-003")
                raise
            return self._set(
                ctx,
                state=ConnectionState.CONNECTED,
                consent_grant_id=new_consent_grant_id,
                consent_version=new_consent_version,
                last_error_code=None,
                upstream_revocation="not_requested",
                account_ref=binding.account_ref,
            )


# --- HC-SDK-023 Capability discovery ----------------------------------------------------------------
class CapabilityResolver:
    def __init__(self, sdk: HealthConnect) -> None:
        self._sdk = sdk

    def resolve(
        self,
        ctx: RequestContext,
        categories: frozenset[DataCategory] | None = None,
        *,
        granted_scopes: frozenset[str] | None = None,
        scope_by_category: dict[DataCategory, str] | None = None,
    ) -> CapabilityReport:
        cats = categories or frozenset(DataCategory) - {DataCategory.CONNECTION}
        entry = self._sdk.registry.entry(ctx.source_id)
        if entry is None or entry.state is not AdapterState.ENABLED:
            return CapabilityReport(
                source_id=ctx.source_id,
                categories=dict.fromkeys(cats, CapabilityStatus.UNKNOWN),
                reason=(entry.reason if entry else "source_not_registered"),
            )
        supported = entry.descriptor.categories
        out: dict[DataCategory, CapabilityStatus] = {}
        for cat in sorted(cats):
            if cat not in supported:
                out[cat] = CapabilityStatus.UNSUPPORTED
                continue
            needed = (scope_by_category or {}).get(cat)
            if needed is not None and granted_scopes is not None and needed not in granted_scopes:
                out[cat] = CapabilityStatus.DENIED
                continue
            decision = self._sdk.engine.decide(
                ctx, Operation.READ, [cat], live_access=entry.descriptor.requires_network
            )
            out[cat] = CapabilityStatus.AVAILABLE if decision.allowed else CapabilityStatus.DENIED
        return CapabilityReport(source_id=ctx.source_id, categories=out)
