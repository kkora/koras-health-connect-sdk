"""Reusable provider adapter contract suite (HC-SDK-092).

``run_contract_suite(factory)`` builds an isolated synthetic SDK, registers a fresh adapter from
``factory`` under a TEST_ONLY policy for its source, and checks the adapter protocol:
descriptor validity and contract version, refusal of unauthorized or foreign-sealed requests,
capability reporting, bounded pagination with opaque cursors, scope/provenance of records,
cancellation, typed errors only, no network access and no secrets in ``repr``.

Each check is reported individually; ``assert_conforms`` raises if any check fails. No live
network test is ever performed; network access attempted by the adapter fails the suite.
"""

from __future__ import annotations

import socket
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from koras_health_connect.abstractions.adapter import (
    AdapterDescriptor,
    AuthorizedReadRequest,
    ProviderAdapter,
    ReadQuery,
    SyncPage,
)
from koras_health_connect.abstractions.contracts import (
    ContractModel,
    DataCategory,
    Destination,
    Operation,
    Purpose,
    RequestContext,
)
from koras_health_connect.core.cancellation import CancellationToken
from koras_health_connect.core.clock import FixedClock
from koras_health_connect.core.errors import HealthConnectError
from koras_health_connect.core.redaction import contains_sensitive_pattern
from koras_health_connect.core.versioning import is_contract_compatible
from koras_health_connect.privacy.consent import ConsentGrant
from koras_health_connect.privacy.source_policy import SourcePolicy, SourceStatus

SUITE_VERSION = "1.0"
_NOW = datetime(2026, 6, 1, tzinfo=UTC)
_lock = threading.RLock()


class ContractCheck(ContractModel):
    name: str
    passed: bool
    detail: str = ""


class ContractReport(ContractModel):
    adapter_id: str
    suite_version: str = SUITE_VERSION
    checks: tuple[ContractCheck, ...]

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)

    def failures(self) -> list[ContractCheck]:
        return [c for c in self.checks if not c.passed]


class AdapterContractError(AssertionError):
    pass


class _NetworkAttempt(Exception):
    pass


@contextmanager
def _no_network() -> Iterator[list[str]]:
    attempts: list[str] = []
    real_connect = socket.socket.connect
    real_gai = socket.getaddrinfo

    def connect(self, address):  # type: ignore[no-untyped-def]
        attempts.append("connect")
        raise _NetworkAttempt("network access attempted")

    def gai(host, *a, **k):  # type: ignore[no-untyped-def]
        attempts.append("dns")
        raise _NetworkAttempt("dns resolution attempted")

    with _lock:
        socket.socket.connect = connect  # type: ignore[method-assign]
        socket.getaddrinfo = gai
        try:
            yield attempts
        finally:
            socket.socket.connect = real_connect  # type: ignore[method-assign]
            socket.getaddrinfo = real_gai


def run_contract_suite(factory: Callable[[], ProviderAdapter], *, max_pages: int = 1000) -> ContractReport:
    from koras_health_connect.core.client import HealthConnect

    checks: list[ContractCheck] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append(ContractCheck(name=name, passed=bool(ok), detail=detail[:200]))

    with _no_network() as attempts:
        try:
            adapter = factory()
            desc = adapter.descriptor
        except Exception as exc:  # noqa: BLE001
            return ContractReport(
                adapter_id="<invalid>",
                checks=(ContractCheck(name="descriptor.valid", passed=False, detail=type(exc).__name__),),
            )
        check("descriptor.valid", isinstance(desc, AdapterDescriptor))
        check("descriptor.contract_compatible", is_contract_compatible(desc.contract_version), desc.contract_version)
        check(
            "descriptor.no_network_required",
            not desc.requires_network,
            "network adapters are verified with mock transports in their own suites",
        )
        check("repr.no_secrets", not contains_sensitive_pattern(repr(adapter)))

        clock = FixedClock(_NOW)
        try:
            policy = SourcePolicy(
                source_id=desc.source_id,
                policy_version="contract-suite",
                status=SourceStatus.TEST_ONLY,
                allowed_categories=desc.categories,
                allowed_purposes=frozenset({Purpose.SYNC}),
                allowed_destinations=frozenset({Destination.CONSUMER_STORAGE}),
                location_allowed=DataCategory.LOCATION in desc.categories,
                extension_namespaces=frozenset({"contract.suite"}),
            )
        except ValueError:
            check("policy.test_policy_constructible", False, "source cannot be given a test policy (e.g. held)")
            return ContractReport(adapter_id=desc.adapter_id, checks=tuple(checks))
        from koras_health_connect.privacy.source_policy import PolicyRegistry, builtin_policies

        baseline = [p for p in builtin_policies() if p.source_id != desc.source_id]
        sdk, verifier = HealthConnect.synthetic(clock=clock, policies=PolicyRegistry([*baseline, policy]))
        grant = verifier.sign(
            ConsentGrant(
                grant_id="contract-grant",
                version=1,
                tenant_id="contract-tenant",
                subject_id="contract-subject",
                source_id=desc.source_id,
                categories=desc.categories,
                purposes=frozenset({Purpose.SYNC}),
                destinations=frozenset({Destination.CONSUMER_STORAGE}),
                issued_at=_NOW - timedelta(days=1),
                expires_at=_NOW + timedelta(days=1),
                issuer="synthetic-issuer",
            )
        )
        sdk.consent_store.put(grant)
        try:
            entry = sdk.register_adapter(adapter)
            check("registry.enabled", entry.state.value == "enabled", entry.reason or "")
        except HealthConnectError as err:
            check("registry.enabled", False, err.code)
            return ContractReport(adapter_id=desc.adapter_id, checks=tuple(checks))

        ctx = RequestContext(
            tenant_id="contract-tenant",
            subject_id="contract-subject",
            source_id=desc.source_id,
            purpose=Purpose.SYNC,
            destination=Destination.CONSUMER_STORAGE,
        )
        cats = frozenset({next(iter(sorted(desc.categories)))})
        query = ReadQuery(categories=cats, page_size=min(5, desc.max_page_size))

        # 1. unauthorized / forged requests must be refused with a typed policy error
        decision = sdk.engine.decide(ctx, Operation.READ, cats)
        forged = AuthorizedReadRequest(context=ctx, query=query, decision=decision, binding="0" * 64)
        check("deny.forged_binding", _raises_policy(lambda: adapter.read_page(forged)))
        # A second SDK with the same policy *and* a valid grant: its seal must still be refused.
        other_sdk, other_verifier = HealthConnect.synthetic(clock=clock, policies=PolicyRegistry([*baseline, policy]))
        other_sdk.consent_store.put(other_verifier.sign(grant.validated_copy(signature=None)))
        foreign_decision = other_sdk.engine.decide(ctx, Operation.READ, cats)
        from koras_health_connect.abstractions.adapter import authorize_read

        if not foreign_decision.allowed:
            check("deny.foreign_engine_seal", False, "harness could not obtain a foreign ALLOW decision")
        else:
            foreign = authorize_read(other_sdk.engine, foreign_decision, ctx, query, desc.adapter_id)
            check("deny.foreign_engine_seal", _raises_policy(lambda: adapter.read_page(foreign)))
        # A correctly bound request whose decision has since expired must be refused.
        valid = sdk.engine.decide(ctx, Operation.READ, cats)
        bound = authorize_read(sdk.engine, valid, ctx, query, desc.adapter_id)
        clock.advance(seconds=sdk.config.decision_ttl_seconds + 1)
        check("deny.expired_decision", _raises_policy(lambda: adapter.read_page(bound)))
        clock.set(_NOW)
        check("deny.non_request_object", _raises_policy(lambda: adapter.read_page(query)))  # type: ignore[arg-type]
        denied_ctx = ctx.model_copy(update={"subject_id": "contract-other-subject"})
        check("deny.missing_consent", _raises_policy(lambda: sdk.read_page(denied_ctx, query)))

        # 2. pagination terminates, cursors opaque, records scoped with provenance
        pages, records, cursor_ok, scope_ok, error = 0, 0, True, True, ""
        q = query
        try:
            while pages < max_pages:
                page = sdk.read_page(ctx, q)
                pages += 1
                records += len(page.records)
                for r in page.records:
                    scope_ok &= (r.scope.tenant_id, r.scope.subject_id) == ("contract-tenant", "contract-subject")
                    scope_ok &= r.provenance.source_id == desc.source_id
                if page.next_cursor is not None:
                    cursor_ok &= "opaque" in repr(page.next_cursor) and not contains_sensitive_pattern(
                        page.next_cursor.value
                    )
                if page.complete:
                    break
                q = query.model_copy(update={"cursor": page.next_cursor})
        except HealthConnectError as err:
            error = err.code
        check("pagination.terminates", pages < max_pages and not error, error or f"pages={pages}")
        check("pagination.cursor_opaque", cursor_ok)
        check("records.scope_and_provenance", scope_ok, f"records={records}")
        check("records.typed_page", isinstance(page, SyncPage) if pages else False)

        # 3. cancellation honored before work
        token = CancellationToken()
        token.cancel("suite")
        check("cancellation.honored", _raises_code(lambda: sdk.read_page(ctx, query, token), "HC-CAN-001"))

        # 4. unsupported capability reported explicitly
        unsupported = [c for c in DataCategory if c not in desc.categories]
        if unsupported:
            uq = ReadQuery(categories=frozenset({unsupported[0]}), page_size=1)
            check("capability.unsupported_denied", _raises_any(lambda: sdk.read_page(ctx, uq)))
        else:
            check("capability.unsupported_denied", True, "adapter supports every category")
        check("network.none_attempted", not attempts, ",".join(attempts))
    return ContractReport(adapter_id=desc.adapter_id, checks=tuple(checks))


def _raises_policy(fn: Callable[[], object]) -> bool:
    try:
        fn()
    except HealthConnectError as err:
        return err.category.value in ("policy", "authorization")
    except Exception:  # noqa: BLE001
        return False
    return False


def _raises_code(fn: Callable[[], object], code: str) -> bool:
    try:
        fn()
    except HealthConnectError as err:
        return err.code == code
    except Exception:  # noqa: BLE001
        return False
    return False


def _raises_any(fn: Callable[[], object]) -> bool:
    try:
        fn()
    except HealthConnectError:
        return True
    except Exception:  # noqa: BLE001
        return False
    return False


def assert_conforms(factory: Callable[[], ProviderAdapter]) -> ContractReport:
    report = run_contract_suite(factory)
    if not report.passed:
        names = ", ".join(c.name for c in report.failures())
        raise AdapterContractError(f"adapter {report.adapter_id} failed contract checks: {names}")
    return report
