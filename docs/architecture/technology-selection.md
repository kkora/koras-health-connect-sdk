# SDK-ARC-001 — Technology and distribution decision proposal

Status SDK-D05/D06 OPEN. This is architecture recommendation, not an implementation commitment or verified consumer compatibility.

| Option | Advantages | Trade-offs | Decision proposal |
|---|---|---|---|
| Python-first library | Strong data transformation, broad server integration, typed schemas and test tooling; plausible match to Python consumers | Packaging/native bridges separate, runtime support and performance need proof | Recommended first reference implementation, pending consumer stack verification |
| TypeScript-first library | Strong JS/web ecosystem, typed contracts, JS consumers | Browser health APIs cannot access native stores directly; binary parsers and server/runtime support to verify | Consider after demand evidence or if consumers prefer JS |
| .NET-first library | Strong typed library, NuGet, enterprise developer ecosystem | Native bridges still separate; ecosystem fit must be validated, distinct from generic enterprise SDK | Revisit if target developers/consumer needs favor it |
| Simultaneous multi-language implementations | Broader immediate reach | Duplicate semantics, test and maintenance effort; risk compatibility drift | Not first release |
| Portable schema plus reference implementation | Clear cross-language contracts and future migration path | Requires disciplined schema/versioning | Adopt as design principle, pending approval |

Proposed Python first: one distribution candidate `koras-health-connect-sdk`, import namespace `koras_health_connect`, source layout `src/`, typed contracts, JSON Schema snapshots, optional parser/provider extras only if independently justified. Supported Python versions and package identifiers are proposed until CI and registry owner/name checks; candidate 3.12+ to validate against target consumer runtime. Avoid mandatory web framework, database, ORM, AI SDK, MCP, hosted telemetry, secrets vendor or cloud dependency. Select maintained HTTP/OAuth/XML/FIT dependencies only after license, security, compatibility, binary redistribution and performance review. Use standard maintained libraries instead of custom protocol/crypto.

Native bridge candidates: Swift package (HealthKit) and Kotlin Android library (Health Connect/Samsung) after platform/app consent requirements and redistribution rights; portable contract envelopes. Separate release and compatibility matrix. No native code in first release. Other languages should consume versioned contracts, not copy private source. 
