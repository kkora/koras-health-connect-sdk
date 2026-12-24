# ADR-009 — OAuth orchestration over an injected transport

Status: Accepted (local engineering).

OAuth 2.0 authorization-code with PKCE (S256) and state is orchestrated by the SDK using standard-library primitives
(`secrets`, `hashlib`, `hmac.compare_digest`); no cryptographic algorithm is implemented by hand. Token exchange and
refresh go through an injected `HttpTransport`. The default transport is `NetworkDisabledTransport`, which raises.
A maintained OAuth client (for example Authlib) can be adapted behind the same protocol when a live provider is
approved. Live flows additionally require `SDKConfig.allow_network=True`, the provider listed in
`enabled_live_providers`, and an APPROVED source policy.
