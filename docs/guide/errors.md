# Error codes (generated)

| Code | Category | Retryable | Message |
|---|---|---|---|
| `HC-VAL-001` | validation | no | Input failed validation. |
| `HC-VAL-002` | validation | no | Input exceeds a configured limit. |
| `HC-VAL-003` | validation | no | Unsupported or unrecognized input format. |
| `HC-VAL-004` | validation | no | Ambiguous or non-existent local time. |
| `HC-VAL-005` | validation | no | Incompatible or unknown unit. |
| `HC-VAL-006` | validation | no | Continuation cursor expired; an explicit reset is required. |
| `HC-AUTH-001` | authorization | no | Request context is missing or inconsistent. |
| `HC-AUTH-002` | authorization | no | Cross-scope access is not permitted. |
| `HC-AUTH-003` | authorization | no | Authorization flow failed. |
| `HC-AUTH-004` | authorization | no | Re-authorization is required. |
| `HC-POL-001` | policy | no | Access denied by data access policy. |
| `HC-POL-002` | policy | no | Source is disabled or on policy hold. |
| `HC-POL-003` | policy | no | Consent is missing, expired or revoked. |
| `HC-POL-004` | policy | no | Policy evaluation failed; access denied. |
| `HC-POL-005` | policy | no | Required audit sink unavailable; operation blocked. |
| `HC-TRN-001` | transport | no | Network access is disabled. |
| `HC-TRN-002` | transport | yes | Transport error. |
| `HC-TMP-001` | transient | yes | Temporary failure; retry later. |
| `HC-RATE-001` | rate_limit | yes | Rate limit reached. |
| `HC-UNAV-001` | unavailable | yes | Source temporarily unavailable. |
| `HC-UNAV-002` | unavailable | no | Capability not supported by source. |
| `HC-CAN-001` | cancelled | no | Operation cancelled. |
| `HC-CFG-001` | configuration | no | Invalid SDK configuration. |
| `HC-CFG-002` | configuration | no | Incompatible adapter or extension. |
| `HC-CON-001` | conflict | yes | Concurrent modification detected. |
| `HC-CON-002` | conflict | no | Identity collision. |
| `HC-NF-001` | not_found | no | Requested item not found. |
| `HC-INT-001` | integrity | no | Integrity check failed. |
| `HC-INT-002` | integrity | no | Durable acknowledgment invalid; checkpoint not advanced. |
| `HC-SYS-001` | internal | no | Internal SDK error. |
