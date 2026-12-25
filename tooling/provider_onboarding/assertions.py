"""Generated Postman test-script fragments (HC-SDK-090).

Rules every fragment follows:

* never ``console.log`` anything, never put a response value, token, identifier or health value into a test name;
* parse JSON defensively, so an empty or non-JSON body is reported as a failed assertion rather than a crash;
* keep pagination cursors (opaque, non-identifying) in environment *current* values only.
"""

from __future__ import annotations

import json

PARSE = (
    "const code = pm.response.code;",
    "const ctype = (pm.response.headers.get('Content-Type') || '').toLowerCase();",
    "let body; try { body = pm.response.json(); } catch (e) { body = undefined; }",
)


def status(expected: int = 200) -> tuple[str, ...]:
    return (f"pm.test('HTTP status is {expected}', () => pm.response.to.have.status({expected}));",)


def json_content() -> tuple[str, ...]:
    return ("if (code < 300) pm.test('response is JSON', () => pm.expect(ctype).to.include('application/json'));",)


def required_fields(path: str, fields: tuple[str, ...], label: str) -> tuple[str, ...]:
    """Assert that ``body<path>`` is an object carrying ``fields`` (presence only, values never inspected)."""
    keys = ", ".join(f"'{f}'" for f in fields)
    return (
        f"if (code === 200) pm.test('{label} has the required fields', () => {{",
        f"  const o = body{path}; pm.expect(o, 'object').to.be.an('object');",
        f"  [{keys}].forEach(k => pm.expect(o, 'field ' + k).to.have.property(k)); }});",
    )


def array_or_empty(path: str, label: str, item_fields: tuple[str, ...] = ()) -> tuple[str, ...]:
    """An absent array is treated as an empty result (several providers omit empty collections)."""
    lines = [
        f"if (code === 200) pm.test('{label}: array, possibly empty', () => {{",
        f"  const a = (body && body{path} !== undefined) ? body{path} : [];",
        "  pm.expect(a).to.be.an('array');",
    ]
    if item_fields:
        keys = ", ".join(f"'{f}'" for f in item_fields)
        lines.append(
            f"  if (a.length) [{keys}].forEach(k => pm.expect(a[0], 'first item field ' + k).to.have.property(k));"
        )
    lines.append("});")
    return tuple(lines)


def cursor(field: str, env_key: str) -> tuple[str, ...]:
    """Validate a pagination cursor and keep it (or clear it) in a local current value for the next-page request."""
    return (
        "if (code === 200) {",
        f"  const next = body ? body['{field}'] : undefined;",
        "  pm.test('pagination cursor is absent or a non-empty string', () => {",
        "    if (next !== undefined && next !== null) pm.expect(next).to.be.a('string').and.not.empty; });",
        f"  if (next) pm.environment.set('{env_key}', next); else pm.environment.unset('{env_key}');",
        "}",
    )


def google_error_model() -> tuple[str, ...]:
    """Collection-level: classify failures using the documented google.rpc.Status error shape."""
    return (
        *PARSE,
        "if (code >= 400) {",
        "  pm.test('error follows the google.rpc.Status model (error.code, error.message, error.status)', () => {",
        "    pm.expect(ctype).to.include('application/json');",
        "    pm.expect(body).to.have.property('error');",
        "    pm.expect(body.error.code).to.eql(code);",
        "    pm.expect(body.error.status).to.be.a('string'); });",
        "  const st = body && body.error ? body.error.status : '';",
        "  if (code === 401)",
        "    pm.test('401 UNAUTHENTICATED: token missing, expired or revoked; get a new token', () =>",
        "    pm.expect(st).to.eql('UNAUTHENTICATED'));",
        "  if (code === 403)",
        "    pm.test('403 PERMISSION_DENIED: scope not granted, user not a test user, or API not enabled', () =>",
        "    pm.expect(st).to.eql('PERMISSION_DENIED'));",
        "  if (code === 429)",
        "    pm.test('429 RESOURCE_EXHAUSTED: quota or rate limit; wait before retrying manually', () =>",
        "    pm.expect(st).to.eql('RESOURCE_EXHAUSTED'));",
        "}",
    )


def generic_error_model() -> tuple[str, ...]:
    """Collection-level failure classification for providers without a published error schema."""
    return (
        *PARSE,
        "if (code === 401) pm.test('401: authentication failed (token missing, expired or revoked)', () =>",
        "  pm.expect(code).to.eql(401));",
        "if (code === 403) pm.test('403: permission denied (consent, scope or program access missing)', () =>",
        "  pm.expect(code).to.eql(403));",
        "if (code === 429) pm.test('429: rate limited; Retry-After honoured before any manual retry', () => {",
        "  const ra = pm.response.headers.get('Retry-After');",
        "  if (ra) pm.expect(Number(ra) >= 0 || !isNaN(Date.parse(ra)),",
        "    'Retry-After is seconds or a date').to.be.true; });",
        "if (code >= 500) pm.test('5xx: provider-side failure; do not retry in a loop', () =>",
        "  pm.expect(code).to.be.at.least(500));",
    )


def raw_jwt_token_response(env_prefix: str) -> tuple[str, ...]:
    """Validate a token returned as the raw response body (a JWT), as Garmin's Personal API client reads it.

    Expiry is taken from the JWT ``exp`` claim, decoded locally. The token and its claims are never printed or put in
    a test name; only the expiry timestamp is kept, plus the token in a local environment current value.
    """
    return (
        *status(200),
        "const tok = (pm.response.text() || '').trim();",
        "pm.test('token is a non-empty JWT (three dot-separated parts)', () =>",
        "  pm.expect(tok.split('.').length).to.eql(3));",
        "let expMs = 0;",
        "try {",
        "  const seg = tok.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');",
        "  const padded = seg + '==='.slice((seg.length + 3) % 4);",
        "  const claims = JSON.parse(CryptoJS.enc.Base64.parse(padded).toString(CryptoJS.enc.Utf8));",
        "  expMs = Number(claims.exp) * 1000;",
        "} catch (e) { expMs = 0; }",
        "pm.test('token carries a future expiry (Garmin documents at most 24 h)', () => {",
        "  pm.expect(expMs).to.be.above(Date.now());",
        "  pm.expect(expMs - Date.now()).to.be.at.most(24 * 3600 * 1000 + 60000); });",
        "if (code === 200 && tok) {",
        f"  pm.environment.set('{env_prefix}_access_token', tok);",
        f"  pm.environment.set('{env_prefix}_token_expires_at', String(expMs));",
        "}",
    )


def require_fresh_token(env_prefix: str, how: str) -> tuple[str, ...]:
    """Pre-request: stop with a clear message instead of sending a request with a missing or expired token."""
    return (
        f"const exp = Number(pm.environment.get('{env_prefix}_token_expires_at') || 0);",
        f"if (!pm.environment.get('{env_prefix}_access_token') || Date.now() > exp - 60000) {{",
        f"  throw new Error({json.dumps('Access token missing or about to expire. ' + how)});",
        "}",
    )


def activation_gate(provider_key: str, label: str) -> tuple[str, ...]:
    """Pre-request for gated providers: never send unless an approval reference is recorded for this machine.

    The gate reads ``<provider>_activation_approval_ref`` (a non-secret reference to a recorded provider approval,
    see PROVIDER-REGISTRATION.md). Without it the request is skipped, so the template cannot be run by accident.
    """
    return (
        f"// Activation gate for {label}: rights and approval must be recorded first (PROVIDER-REGISTRATION.md).",
        f"const ref = pm.environment.get('{provider_key}_activation_approval_ref') || '';",
        "if (!/^APPROVAL-[A-Za-z0-9._-]{3,}$/.test(ref)) {",
        f"  pm.execution.skipRequest(); // {label} is not authorized: request intentionally not sent",
        "}",
    )
