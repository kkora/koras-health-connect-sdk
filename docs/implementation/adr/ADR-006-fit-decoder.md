# ADR-006 — FIT import deferred pending licence review

Status: **Superseded**. FIT decoding is excluded from the public distribution until SDK-D11 is resolved.

The FIT Protocol License Agreement treats the protocol documentation as licensed, confidential technology. It
limits use to internal business purposes and restricts distributing FIT functionality or derivatives under
licences that grant modification rights (see [fit-licensing.md](../fit-licensing.md)). Redistribution rights for
an independent FIT implementation are unresolved.

Decision:

- the public SDK recognises FIT files by their header signature and refuses them with `HC-VAL-003`
  (`fit_licence_pending`);
- the `file.fit` source policy is DISABLED;
- the decoder developed locally is kept only on the local branch `local/fit-implementation`;
- HC-SDK-012 is BLOCKED_EXTERNAL_PERMISSION.

FIT support is restored only after the owner records a licence decision.
