# Security policy

## Supported versions

Nothing has been released. Security fixes are made on `develop` and will apply to the first release once there
is one.

## Reporting a vulnerability

Please report suspected vulnerabilities privately through GitHub's **"Report a vulnerability"** link on the
repository's Security tab. If private vulnerability reporting is not enabled, contact the maintainer
(`kkora`) through GitHub without disclosing details publicly. Do not open a public issue.

Include:

- the affected component and version or commit;
- a description of the impact;
- steps to reproduce, using **synthetic data only**.

Never send real health data, real GPS routes, tokens or provider credentials, even to demonstrate an issue.

The maintainer will acknowledge a report, assess it and coordinate a fix and disclosure. Response times are
best-effort; there is no service-level commitment.

## Scope

In scope: the `koras_health_connect` package, the JSON Schemas, the native bridge contract sources under
`mobile/`, the samples (including the local reference API) and the repository tooling.

Out of scope:

- vulnerabilities in third-party provider platforms or vendor SDKs;
- the consuming product's own infrastructure (storage, key management, consent issuance, audit retention);
- findings that need live provider access, which this repository does not enable.

## Security design summary

| Area | Behaviour |
| --- | --- |
| Network | Off by default: the default transport refuses all requests, and tests block non-loopback sockets. Live access needs an APPROVED source policy, `allow_network`, and the provider listed in `enabled_live_providers`. |
| Authorization | The policy engine fails closed and seals each decision with an HMAC bound to its request context. Consent grants are signed, and only the latest version counts. Source policies can only narrow access. |
| Held providers | Strava and Oura, plus any ID starting with their names, are refused in configuration, policy and the registry. |
| Untrusted input | XML is parsed with `defusedxml`. CSV and JSON are parsed under byte, record, element and depth limits; FIT files are refused. Parsers return typed, value-free errors. |
| Secrets | Tokens are held as `SecretStr` and encrypted at rest through a vault interface (AES-256-GCM reference). Recorded requests and logs mask credentials. Error messages and audit events never include values. |
| Data leaving the boundary | AI disclosure and export use an allow-list projection without identifiers, location or extensions unless policy permits them. Both check retention and are audited. |
| Supply chain | `tooling/scan_secrets.py` checks the tree and the built artifacts. CI runs bandit, pip-audit and a copyleft licence check, and the release check produces a CycloneDX SBOM. |

Passing tests and scans are evidence of local behaviour only. They are not a security certification, a
penetration test, or a statement of regulatory compliance. See
[known limitations](docs/implementation/known-limitations.md).
