"""OAuth 2.0 authorization-code flow with PKCE (HC-SDK-016, ADR-009).

The consumer owns the callback endpoint; the SDK builds the authorization URL, binds a
single-use ``state`` to the request context and a PKCE verifier, validates the callback (state,
exact redirect URI, provider errors) and exchanges the code through an injected transport.
A flow can start only for a source whose policy is APPROVED with live access, the SDK is configured
for network access and the provider is listed in ``enabled_live_providers``; consent for the
``connection`` category is required. Token and secret values never leave the token store.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import threading
from datetime import datetime, timedelta
from typing import Annotated
from urllib.parse import urlencode

from pydantic import Field, SecretStr, StringConstraints, field_validator

from koras_health_connect.abstractions.contracts import (
    ContractModel,
    DataCategory,
    Operation,
    OperationOutcome,
    RequestContext,
    SourceId,
)
from koras_health_connect.authentication.tokens import ConnectionKey, TokenSet, TokenStore
from koras_health_connect.authentication.transport import (
    HttpResponse,
    HttpTransport,
    NetworkDisabledTransport,
    require_https,
)
from koras_health_connect.core.client import HealthConnect
from koras_health_connect.core.errors import (
    AuthorizationError,
    ContractValidationError,
    HealthConnectError,
    PolicyDeniedError,
    RateLimitedError,
    SourceUnavailableError,
    TransportError,
)
from koras_health_connect.privacy.audit import AuditAction
from koras_health_connect.privacy.engine import denial_code


class OAuthProviderConfig(ContractModel):
    source_id: SourceId
    authorize_url: str
    token_url: str
    revoke_url: str | None = None
    client_id: Annotated[str, StringConstraints(min_length=1, max_length=256)]
    client_secret: SecretStr | None = Field(default=None, repr=False)
    redirect_uri: str
    scopes: frozenset[Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.:/-]{1,128}$")]]
    use_pkce: bool = True
    state_ttl_seconds: int = Field(default=600, ge=30, le=3600)

    @field_validator("authorize_url", "token_url", "redirect_uri")
    @classmethod
    def _https(cls, v: str) -> str:
        return require_https(v)

    @field_validator("revoke_url")
    @classmethod
    def _https_opt(cls, v: str | None) -> str | None:
        return require_https(v) if v else v


class AuthorizationRequest(ContractModel):
    url: str
    state: str = Field(repr=False)
    expires_at: datetime


class _Pending(ContractModel):
    ctx_fingerprint: str
    principal: str  # tenant/subject/source without the caller-chosen connection ID (quota key)
    connection_id: str
    verifier: str | None
    expires_at: datetime
    scopes: frozenset[str]


def _fingerprint(ctx: RequestContext) -> str:
    parts = (ctx.tenant_id, ctx.subject_id, ctx.source_id, ctx.connection_id or "")
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def _pkce() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def map_provider_error(resp: HttpResponse) -> HealthConnectError:
    if resp.status == 429:
        ra = resp.header("Retry-After")
        return RateLimitedError(retry_after=float(ra) if ra and ra.replace(".", "", 1).isdigit() else None)
    if resp.status >= 500:
        return SourceUnavailableError()
    code = "invalid_request"
    try:
        body = resp.json_body()
        if isinstance(body, dict) and isinstance(body.get("error"), str):
            code = body["error"][:64]
    except ContractValidationError:
        pass
    if code == "invalid_grant":
        from koras_health_connect.core.errors import ReauthorizationRequiredError

        return ReauthorizationRequiredError()
    return AuthorizationError(code="HC-AUTH-003", details={"provider_error": code})


class OAuthClient:
    MAX_PENDING = 10_000  # outstanding authorization flows per client
    MAX_PENDING_PER_CONTEXT = 5  # per tenant/subject/source, whatever connection IDs are used

    def __init__(
        self,
        sdk: HealthConnect,
        config: OAuthProviderConfig,
        tokens: TokenStore,
        transport: HttpTransport | None = None,
    ) -> None:
        self._sdk = sdk
        self.config = config
        self._tokens = tokens
        self._transport = transport or NetworkDisabledTransport()
        self._pending: dict[str, _Pending] = {}
        self._lock = threading.Lock()

    def _authorize(self, ctx: RequestContext) -> None:
        if ctx.source_id != self.config.source_id:
            raise AuthorizationError("Context source does not match the OAuth provider.")
        decision = self._sdk.engine.decide(ctx, Operation.CONNECT, {DataCategory.CONNECTION}, live_access=True)
        self._sdk.audit.record(
            ctx,
            AuditAction.CONNECTION_CHANGED,
            OperationOutcome.SUCCESS if decision.allowed else OperationOutcome.DENIED,
            decision=decision,
        )
        if not decision.allowed:
            raise PolicyDeniedError(code=denial_code(decision), details={"reasons": ",".join(decision.reasons)[:256]})
        if ctx.source_id not in self._sdk.config.enabled_live_providers:
            raise PolicyDeniedError(code="HC-POL-002", details={"reason": "provider_not_enabled"})

    def begin(self, ctx: RequestContext, connection_id: str) -> AuthorizationRequest:
        if ctx.connection_id is not None and ctx.connection_id != connection_id:
            raise AuthorizationError("Context is bound to a different connection.")
        ctx = ctx.model_copy(update={"connection_id": connection_id})  # one source of truth for the target
        self._authorize(ctx)
        state = secrets.token_urlsafe(32)
        params = {
            "response_type": "code",
            "client_id": self.config.client_id,
            "redirect_uri": self.config.redirect_uri,
            "scope": " ".join(sorted(self.config.scopes)),
            "state": state,
        }
        verifier = None
        if self.config.use_pkce:
            verifier, challenge = _pkce()
            params.update(code_challenge=challenge, code_challenge_method="S256")
        now = self._sdk.clock.now()
        expires = now + timedelta(seconds=self.config.state_ttl_seconds)
        with self._lock:
            for stale in [k for k, v in self._pending.items() if v.expires_at <= now]:
                del self._pending[stale]  # abandoned flows never accumulate
            principal = _fingerprint(ctx.model_copy(update={"connection_id": None}))
            mine = [k for k, v in self._pending.items() if v.principal == principal]
            for oldest in mine[: max(0, len(mine) - self.MAX_PENDING_PER_CONTEXT + 1)]:
                del self._pending[oldest]  # a principal only ever displaces its own oldest flows
            if len(self._pending) >= self.MAX_PENDING:  # memory backstop across many contexts
                raise RateLimitedError(details={"reason": "too_many_pending_authorizations"})
            self._pending[state] = _Pending(
                ctx_fingerprint=_fingerprint(ctx),
                principal=principal,
                connection_id=connection_id,
                verifier=verifier,
                expires_at=expires,
                scopes=self.config.scopes,
            )
        return AuthorizationRequest(
            url=f"{self.config.authorize_url}?{urlencode(params)}", state=state, expires_at=expires
        )

    def complete(
        self, ctx: RequestContext, *, state: str, redirect_uri: str, code: str | None = None, error: str | None = None
    ) -> ConnectionKey:
        with self._lock:
            # Single use, even on failure: a state presented from the wrong context is consumed too, because a
            # leaked state means the flow may be compromised (fail closed; the user simply starts again).
            pending = self._pending.pop(state, None)
        if pending is not None:
            if ctx.connection_id is not None and ctx.connection_id != pending.connection_id:
                raise AuthorizationError(code="HC-AUTH-003", details={"reason": "connection_mismatch"})
            ctx = ctx.model_copy(update={"connection_id": pending.connection_id})
        if pending is None or not hmac.compare_digest(pending.ctx_fingerprint, _fingerprint(ctx)):
            raise AuthorizationError(code="HC-AUTH-003", details={"reason": "state_mismatch"})
        if self._sdk.clock.now() >= pending.expires_at:
            raise AuthorizationError(code="HC-AUTH-003", details={"reason": "state_expired"})
        if redirect_uri != self.config.redirect_uri:
            raise AuthorizationError(code="HC-AUTH-003", details={"reason": "redirect_mismatch"})
        if error is not None:
            raise AuthorizationError(code="HC-AUTH-003", details={"reason": "provider_denied"})
        if not code:
            raise AuthorizationError(code="HC-AUTH-003", details={"reason": "missing_code"})
        self._authorize(ctx)  # re-check consent and policy at completion time
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.config.redirect_uri,
            "client_id": self.config.client_id,
        }
        if pending.verifier:
            form["code_verifier"] = pending.verifier
        if self.config.client_secret is not None:
            form["client_secret"] = self.config.client_secret.get_secret_value()
        tokens = self._exchange(form, requested=pending.scopes)
        key = ConnectionKey(
            tenant_id=ctx.tenant_id,
            subject_id=ctx.subject_id,
            source_id=ctx.source_id,
            connection_id=pending.connection_id,
        )
        # Never replace a live connection's token: a completed flow only fills an empty slot (new connection,
        # revoked, or reauthorization required), and reconnect() then verifies the account and consent.
        self._tokens.put(key, tokens, ctx=ctx, overwrite=False)
        return key

    def refresh_grant(self, ctx: RequestContext, refresh_token: SecretStr, granted_scopes: frozenset[str]) -> TokenSet:
        """Exchange a refresh token. Authorization is re-checked and only previously granted scopes are accepted."""
        self._authorize(ctx)
        form = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token.get_secret_value(),
            "client_id": self.config.client_id,
        }
        if self.config.client_secret is not None:
            form["client_secret"] = self.config.client_secret.get_secret_value()
        return self._exchange(form, requested=granted_scopes, previous_refresh=refresh_token)

    def _exchange(
        self, form: dict[str, str], *, requested: frozenset[str], previous_refresh: SecretStr | None = None
    ) -> TokenSet:
        try:
            resp = self._transport.request(
                "POST", self.config.token_url, form=form, headers={"Accept": "application/json"}
            )
        except HealthConnectError:
            raise
        except Exception as exc:
            raise TransportError() from exc
        if resp.status != 200:
            raise map_provider_error(resp)
        body = resp.json_body()
        if not isinstance(body, dict) or not isinstance(body.get("access_token"), str):
            raise ContractValidationError("Token response missing access_token.", details={"check": "token_response"})
        if str(body.get("token_type", "bearer")).lower() != "bearer":
            raise ContractValidationError("Unsupported token type.", details={"check": "token_type"})
        raw_scope = body.get("scope", " ".join(requested))
        if not isinstance(raw_scope, str):
            raise ContractValidationError("Token response scope is not a string.", details={"check": "token_scope"})
        granted = frozenset(t for t in re.split(r"[\s,]+", raw_scope) if t)  # space (RFC 6749) or comma delimited
        if not granted <= requested:
            raise AuthorizationError(code="HC-AUTH-003", details={"reason": "scope_escalation"})
        expires_at = self._expiry(body.get("expires_in"))
        refresh = body.get("refresh_token")
        return TokenSet(
            access_token=SecretStr(body["access_token"]),
            refresh_token=SecretStr(refresh) if isinstance(refresh, str) else previous_refresh,
            expires_at=expires_at,
            scopes=granted,
        )

    def _expiry(self, expires_in: object) -> datetime | None:
        """``expires_in`` as a JSON number or numeric string. Absent means "unknown" (no expiry recorded); a
        present but invalid value is rejected, never read as "never expires"."""
        if expires_in is None:
            return None
        numeric = isinstance(expires_in, (int, float)) and not isinstance(expires_in, bool)
        text = isinstance(expires_in, str) and re.fullmatch(r"\d{1,10}(\.\d{1,6})?", expires_in.strip()) is not None
        seconds = float(expires_in) if numeric or text else None  # type: ignore[arg-type]
        if seconds is None or not 0 < seconds <= 10 * 365 * 86400:
            raise ContractValidationError("Invalid token expiry.", details={"check": "expires_in"})
        return self._sdk.clock.now() + timedelta(seconds=seconds)

    def pending_count(self) -> int:
        with self._lock:
            return len(self._pending)
