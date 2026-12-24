import pytest

from koras_health_connect.core.errors import ConfigurationError, IntegrityError, NotFoundError
from koras_health_connect.core.redaction import contains_sensitive_pattern
from koras_health_connect.privacy.encryption import (
    AesGcmVault,
    InMemoryTestVault,
    SecretVault,
    StorageCapabilities,
    require_secure,
)

pytestmark = pytest.mark.feature("HC-SDK-072")


def test_production_rejects_plaintext_and_synthetic_vaults():
    with pytest.raises(ConfigurationError):
        require_secure(InMemoryTestVault.capabilities, production=True)
    with pytest.raises(ConfigurationError):
        require_secure(StorageCapabilities(encrypted_at_rest=False), production=True)
    require_secure(InMemoryTestVault.capabilities, production=False)
    require_secure(StorageCapabilities(encrypted_at_rest=True), production=True)


def test_test_vault_conformance_and_repr_hides_values():
    v = InMemoryTestVault()
    assert isinstance(v, SecretVault)
    v.put("k", b"s3cr3t-token")
    assert v.get("k") == b"s3cr3t-token" and "s3cr3t" not in repr(v)
    assert v.delete("k") and not v.delete("k")
    with pytest.raises(NotFoundError):
        v.get("k")


def test_aes_gcm_vault_encrypts_authenticates_and_binds_slots():
    v = AesGcmVault(AesGcmVault.generate_key(), attestation_ref="kms-policy-ref")
    assert isinstance(v, SecretVault) and v.capabilities.encrypted_at_rest
    require_secure(v.capabilities, production=True)
    v.put("a", b"refresh-token-A")
    v.put("b", b"refresh-token-B")
    assert b"refresh-token-A" not in v.raw_ciphertext("a")
    assert v.get("a") == b"refresh-token-A"
    v.put("a2", b"refresh-token-A")
    assert v.raw_ciphertext("a")[:12] != v.raw_ciphertext("a2")[:12]  # fresh nonces
    v._swap_for_test("a", "b")
    with pytest.raises(IntegrityError):
        v.get("a")
    assert not contains_sensitive_pattern(repr(v))


@pytest.mark.parametrize("key", [b"short", b"x" * 16, "x" * 32])
def test_aes_gcm_vault_requires_256_bit_key(key):
    with pytest.raises(ConfigurationError):
        AesGcmVault(key)  # type: ignore[arg-type]


def test_encryption_capability_failure_blocks_production_storage():
    class BrokenVault(InMemoryTestVault):
        capabilities = StorageCapabilities(
            encrypted_at_rest=False, synthetic_only=False, attestation_ref="claims-but-no"
        )

    with pytest.raises(ConfigurationError):
        require_secure(BrokenVault.capabilities, production=True)
