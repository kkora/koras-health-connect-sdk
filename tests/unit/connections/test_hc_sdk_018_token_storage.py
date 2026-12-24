import threading

import pytest
from pydantic import SecretStr

from koras_health_connect.authentication.tokens import ConnectionKey, TokenSet, TokenStore
from koras_health_connect.core.errors import ConcurrencyConflictError, ConfigurationError, IntegrityError
from koras_health_connect.core.redaction import contains_sensitive_pattern
from koras_health_connect.privacy.audit import AuditLogger, InMemoryAuditSink
from koras_health_connect.privacy.encryption import AesGcmVault, InMemoryTestVault
from tests.support.factories import ctx

pytestmark = pytest.mark.feature("HC-SDK-018")
K1 = ConnectionKey(tenant_id="tenant-a", subject_id="subject-1", source_id="example_cloud", connection_id="c1")
K2 = K1.model_copy(update={"tenant_id": "tenant-b"})


def tokens(v="at-secret-value", version=1):
    return TokenSet(
        access_token=SecretStr(v), refresh_token=SecretStr("rt-secret-value"), scopes=frozenset({"a"}), version=version
    )


def test_plaintext_or_missing_secure_vault_rejected_outside_synthetic():
    with pytest.raises(ConfigurationError):
        TokenStore(InMemoryTestVault(), production=True)
    TokenStore(InMemoryTestVault(), production=False)
    TokenStore(AesGcmVault(AesGcmVault.generate_key()), production=True)


def test_two_scope_isolation_and_opaque_slots():
    vault = AesGcmVault(AesGcmVault.generate_key())
    store = TokenStore(vault, production=True)
    store.put(K1, tokens())
    assert store.get(K2) is None and store.get(K1).access_token.get_secret_value() == "at-secret-value"
    slot = store._slot(K1)
    assert "tenant-a" not in slot and b"at-secret-value" not in vault.raw_ciphertext(slot)


def test_concurrent_replacement_only_one_rotation_wins():
    store = TokenStore(AesGcmVault(AesGcmVault.generate_key()), production=True)
    store.put(K1, tokens())
    wins, losses = [], []

    def rotate(i):
        try:
            wins.append(store.rotate(K1, 1, tokens(f"new-{i}")))
        except ConcurrencyConflictError:
            losses.append(i)

    ts = [threading.Thread(target=rotate, args=(i,)) for i in range(10)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len(wins) == 1 and len(losses) == 9 and store.get(K1).version == 2


def test_redaction_deletion_and_audit_without_values():
    sink = InMemoryAuditSink()
    store = TokenStore(AesGcmVault(AesGcmVault.generate_key()), production=True, audit=AuditLogger(sink))
    store.put(K1, tokens(), ctx=ctx(source="example_cloud"))
    t = store.get(K1)
    assert "at-secret-value" not in repr(t) and "at-secret-value" not in str(store.metadata(K1).to_json_dict())
    assert store.delete(K1, ctx=ctx(source="example_cloud")) and store.get(K1) is None and not store.delete(K1)
    actions = [e.action.value for e in sink.events()]
    assert actions == ["token_stored", "token_deleted"]
    audit_blob = str([e.to_json_dict() for e in sink.events()])
    assert "at-secret-value" not in audit_blob and "rt-secret-value" not in audit_blob and "tenant-a" not in audit_blob
    assert not contains_sensitive_pattern(repr(store))


def test_vault_error_and_corrupt_record_typed():
    class Broken(InMemoryTestVault):
        def get(self, key):
            return b"not json"

    store = TokenStore(Broken(), production=False)
    with pytest.raises(IntegrityError):
        store.get(K1)


def test_put_never_resets_version_so_stale_rotation_fails():
    store = TokenStore(AesGcmVault(AesGcmVault.generate_key()), production=True)
    store.put(K1, tokens())
    store.rotate(K1, 1, tokens("v2"))
    store.put(K1, tokens("reauthorized", version=1))  # re-authorization writes a fresh set
    assert store.get(K1).version == 3
    with pytest.raises(ConcurrencyConflictError):
        store.rotate(K1, 1, tokens("stale-refresh"))


def test_stale_rotation_fails_across_delete_and_reauthorization():
    store = TokenStore(AesGcmVault(AesGcmVault.generate_key()), production=True)
    store.put(K1, tokens())
    stale = store.get(K1)
    store.delete(K1)
    store.put(K1, tokens("reauthorized"))
    assert store.get(K1).version == stale.version  # versions alone would collide after delete
    with pytest.raises(ConcurrencyConflictError):
        store.rotate(K1, stale.version, tokens("stale-refresh"), expected_generation=stale.generation)
