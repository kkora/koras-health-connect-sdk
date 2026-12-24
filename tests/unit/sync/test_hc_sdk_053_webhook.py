import base64
import hashlib
import hmac
import json

import pytest

from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.connections.manager import AccountMapping
from koras_health_connect.core.clock import FixedClock
from koras_health_connect.core.errors import AuthorizationError, ContractValidationError
from koras_health_connect.synchronization.webhook import (
    SignatureEncoding,
    SignatureScheme,
    WebhookDispatcher,
    WebhookEvent,
    WebhookVerifier,
)
from tests.support.factories import T0, ctx

pytestmark = pytest.mark.feature("HC-SDK-053")
SECRET = b"s" * 32
SCHEME = SignatureScheme(
    signature_header="X-Sig", timestamp_header="X-Ts", encoding=SignatureEncoding.HEX, separator="."
)


def parser(body):
    d = json.loads(body)
    return WebhookEvent(
        source_id="example_cloud",
        event_id=d["id"],
        event_type=d["type"],
        account_id=d["account"],
        category=DataCategory.ACTIVITY,
    )


def signed(body: bytes, ts=None, secret=SECRET, scheme=SCHEME):
    ts = str(int(T0.timestamp())) if ts is None else ts
    mac = hmac.new(secret, ts.encode() + scheme.separator.encode() + body, hashlib.sha256).digest()
    sig = mac.hex() if scheme.encoding is SignatureEncoding.HEX else base64.b64encode(mac).decode()
    return {"X-Sig": sig, "X-Ts": ts}


def dispatcher(clock=None, tenant="tenant-a"):
    accounts = AccountMapping()
    accounts.bind(ctx(source="example_cloud", connection="conn-1"), "acct-1")
    v = WebhookVerifier("example_cloud", SCHEME, lambda: SECRET, clock=clock or FixedClock(T0))
    return WebhookDispatcher(v, parser, accounts, tenant_id=tenant)


BODY = json.dumps({"id": "evt-1", "type": "activity.updated", "account": "acct-1"}).encode()


def test_valid_event_yields_scoped_trigger_not_mutation():
    t = dispatcher().handle(signed(BODY), BODY)
    assert (t.context.tenant_id, t.context.subject_id, t.context.connection_id) == ("tenant-a", "subject-1", "conn-1")
    assert t.categories == {DataCategory.ACTIVITY} and t.context.purpose.value == "sync"


@pytest.mark.parametrize("tamper", ["bad_sig", "skew", "missing", "wrong_secret"])
def test_invalid_signature_skew_and_missing_rejected(tamper):
    d = dispatcher()
    headers = signed(BODY)
    if tamper == "bad_sig":
        headers["X-Sig"] = "00" * 32
    elif tamper == "skew":
        headers = signed(BODY, ts=str(int(T0.timestamp()) - 1000))
    elif tamper == "missing":
        headers = {}
    else:
        headers = signed(BODY, secret=b"x" * 32)
    with pytest.raises(AuthorizationError):
        d.handle(headers, BODY)


def test_replay_and_delivery_retry_with_new_signature():
    d = dispatcher()
    h = signed(BODY)
    d.handle(h, BODY)
    with pytest.raises(AuthorizationError):
        d.handle(h, BODY)
    d.handle(signed(BODY, ts=str(int(T0.timestamp()) + 5)), BODY)  # a genuine retry is re-signed


def test_invalid_tenant_and_base64_scheme_and_oversize():
    with pytest.raises(AuthorizationError):
        dispatcher(tenant="tenant-z").handle(signed(BODY), BODY)
    b64 = SignatureScheme(signature_header="X-Sig", timestamp_header="X-Ts", encoding=SignatureEncoding.BASE64)
    v = WebhookVerifier("example_cloud", b64, lambda: SECRET, clock=FixedClock(T0))
    v.verify(signed(BODY, scheme=b64), BODY)
    with pytest.raises(ContractValidationError):
        dispatcher().handle(signed(b"x" * 300_000), b"x" * 300_000)
