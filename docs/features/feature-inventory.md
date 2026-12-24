# SDK-FEA-001 — Master feature inventory

All 95 original IDs and exact names preserved. Proposed scope; NOT_STARTED / NOT_ACCEPTED across every record.

| Proposed wave | Count |
|---|---:|
| W1 | 33 |
| W2 | 19 |
| W3 | 19 |
| W4 | 21 |
| W5 | 3 |
| Total | 95 |

## Provider connectivity — 15

| ID | Feature | Proposed wave | Disposition |
|---|---|---|---|
| [HC-SDK-001](specs/HC-SDK-001.md) | Garmin integration | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-002](specs/HC-SDK-002.md) | Strava integration | W4 | POLICY_HOLD |
| [HC-SDK-003](specs/HC-SDK-003.md) | Apple HealthKit integration | W5 | CONDITIONAL_MOBILE |
| [HC-SDK-004](specs/HC-SDK-004.md) | Android Health Connect integration | W5 | CONDITIONAL_MOBILE |
| [HC-SDK-005](specs/HC-SDK-005.md) | Fitbit integration | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-006](specs/HC-SDK-006.md) | WHOOP integration | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-007](specs/HC-SDK-007.md) | Oura integration | W4 | POLICY_HOLD |
| [HC-SDK-008](specs/HC-SDK-008.md) | Polar integration | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-009](specs/HC-SDK-009.md) | COROS integration | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-010](specs/HC-SDK-010.md) | Samsung Health integration | W5 | CONDITIONAL_MOBILE |
| [HC-SDK-011](specs/HC-SDK-011.md) | Suunto integration | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-012](specs/HC-SDK-012.md) | FIT file import | W2 | PROPOSED_MVP |
| [HC-SDK-013](specs/HC-SDK-013.md) | GPX file import | W2 | PROPOSED_MVP |
| [HC-SDK-014](specs/HC-SDK-014.md) | TCX file import | W2 | PROPOSED_MVP |
| [HC-SDK-015](specs/HC-SDK-015.md) | CSV and JSON import | W2 | PROPOSED_MVP |

## Connection management — 10

| ID | Feature | Proposed wave | Disposition |
|---|---|---|---|
| [HC-SDK-016](specs/HC-SDK-016.md) | OAuth 2.0 authentication | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-017](specs/HC-SDK-017.md) | Automatic token refresh | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-018](specs/HC-SDK-018.md) | Secure token storage | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-019](specs/HC-SDK-019.md) | Multiple provider connections | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-020](specs/HC-SDK-020.md) | Connection health monitoring | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-021](specs/HC-SDK-021.md) | Reconnection management | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-022](specs/HC-SDK-022.md) | Consent and permission management | W1 | PROPOSED_MVP |
| [HC-SDK-023](specs/HC-SDK-023.md) | Provider capability discovery | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-024](specs/HC-SDK-024.md) | Connection revocation | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-025](specs/HC-SDK-025.md) | Provider account mapping | W4 | CONDITIONAL_PROVIDER |

## Fitness and health data — 25

| ID | Feature | Proposed wave | Disposition |
|---|---|---|---|
| [HC-SDK-026](specs/HC-SDK-026.md) | Running activities | W2 | PROPOSED_MVP |
| [HC-SDK-027](specs/HC-SDK-027.md) | Walking activities | W3 | PROPOSED_LATER |
| [HC-SDK-028](specs/HC-SDK-028.md) | Cycling activities | W3 | PROPOSED_LATER |
| [HC-SDK-029](specs/HC-SDK-029.md) | Swimming activities | W3 | PROPOSED_LATER |
| [HC-SDK-030](specs/HC-SDK-030.md) | Strength training | W3 | PROPOSED_LATER |
| [HC-SDK-031](specs/HC-SDK-031.md) | Multisport and triathlon | W3 | PROPOSED_LATER |
| [HC-SDK-032](specs/HC-SDK-032.md) | Heart rate | W2 | PROPOSED_MVP |
| [HC-SDK-033](specs/HC-SDK-033.md) | Resting heart rate | W3 | PROPOSED_LATER |
| [HC-SDK-034](specs/HC-SDK-034.md) | Heart rate variability (HRV) | W3 | PROPOSED_LATER |
| [HC-SDK-035](specs/HC-SDK-035.md) | VO₂ max | W3 | PROPOSED_LATER |
| [HC-SDK-036](specs/HC-SDK-036.md) | Sleep duration and stages | W3 | PROPOSED_LATER |
| [HC-SDK-037](specs/HC-SDK-037.md) | Recovery and readiness | W3 | PROPOSED_LATER |
| [HC-SDK-038](specs/HC-SDK-038.md) | Stress levels | W3 | PROPOSED_LATER |
| [HC-SDK-039](specs/HC-SDK-039.md) | Blood oxygen | W3 | PROPOSED_LATER |
| [HC-SDK-040](specs/HC-SDK-040.md) | Respiratory rate | W3 | PROPOSED_LATER |
| [HC-SDK-041](specs/HC-SDK-041.md) | Body weight and composition | W3 | PROPOSED_LATER |
| [HC-SDK-042](specs/HC-SDK-042.md) | Calories and energy expenditure | W2 | PROPOSED_MVP |
| [HC-SDK-043](specs/HC-SDK-043.md) | Steps and daily activity | W3 | PROPOSED_LATER |
| [HC-SDK-044](specs/HC-SDK-044.md) | Nutrition and hydration | W3 | PROPOSED_LATER |
| [HC-SDK-045](specs/HC-SDK-045.md) | GPS and elevation | W2 | PROPOSED_MVP |
| [HC-SDK-046](specs/HC-SDK-046.md) | Training load | W3 | PROPOSED_LATER |
| [HC-SDK-047](specs/HC-SDK-047.md) | Running dynamics | W3 | PROPOSED_LATER |
| [HC-SDK-048](specs/HC-SDK-048.md) | Power, cadence and speed | W2 | PROPOSED_MVP |
| [HC-SDK-049](specs/HC-SDK-049.md) | Workout laps and splits | W2 | PROPOSED_MVP |
| [HC-SDK-050](specs/HC-SDK-050.md) | Personal records and race results | W3 | PROPOSED_LATER |

## Synchronization — 10

| ID | Feature | Proposed wave | Disposition |
|---|---|---|---|
| [HC-SDK-051](specs/HC-SDK-051.md) | Initial historical data import | W2 | PROPOSED_MVP |
| [HC-SDK-052](specs/HC-SDK-052.md) | Incremental synchronization | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-053](specs/HC-SDK-053.md) | Webhook-based synchronization | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-054](specs/HC-SDK-054.md) | Scheduled synchronization | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-055](specs/HC-SDK-055.md) | Manual synchronization | W2 | PROPOSED_MVP |
| [HC-SDK-056](specs/HC-SDK-056.md) | Failed synchronization retry | W2 | PROPOSED_MVP |
| [HC-SDK-057](specs/HC-SDK-057.md) | Cross-provider activity deduplication | W2 | PROPOSED_MVP |
| [HC-SDK-058](specs/HC-SDK-058.md) | Data conflict resolution | W2 | PROPOSED_MVP |
| [HC-SDK-059](specs/HC-SDK-059.md) | Historical backfill | W4 | CONDITIONAL_PROVIDER |
| [HC-SDK-060](specs/HC-SDK-060.md) | Synchronization checkpoint and status | W2 | PROPOSED_MVP |

## Universal data model — 10

| ID | Feature | Proposed wave | Disposition |
|---|---|---|---|
| [HC-SDK-061](specs/HC-SDK-061.md) | Unified activity schema | W1 | PROPOSED_MVP |
| [HC-SDK-062](specs/HC-SDK-062.md) | Unified wellness schema | W1 | PROPOSED_MVP |
| [HC-SDK-063](specs/HC-SDK-063.md) | Unified sleep schema | W1 | PROPOSED_MVP |
| [HC-SDK-064](specs/HC-SDK-064.md) | Unified workout schema | W1 | PROPOSED_MVP |
| [HC-SDK-065](specs/HC-SDK-065.md) | Unified body measurement schema | W1 | PROPOSED_MVP |
| [HC-SDK-066](specs/HC-SDK-066.md) | Metric and imperial conversion | W1 | PROPOSED_MVP |
| [HC-SDK-067](specs/HC-SDK-067.md) | Time zone normalization | W1 | PROPOSED_MVP |
| [HC-SDK-068](specs/HC-SDK-068.md) | Data provenance and source tracking | W1 | PROPOSED_MVP |
| [HC-SDK-069](specs/HC-SDK-069.md) | Data quality validation | W1 | PROPOSED_MVP |
| [HC-SDK-070](specs/HC-SDK-070.md) | Provider-specific metric preservation | W1 | PROPOSED_MVP |

## Security and privacy — 12

| ID | Feature | Proposed wave | Disposition |
|---|---|---|---|
| [HC-SDK-071](specs/HC-SDK-071.md) | User and tenant isolation | W1 | PROPOSED_MVP |
| [HC-SDK-072](specs/HC-SDK-072.md) | Encryption | W1 | PROPOSED_MVP |
| [HC-SDK-073](specs/HC-SDK-073.md) | Data classification | W1 | PROPOSED_MVP |
| [HC-SDK-074](specs/HC-SDK-074.md) | Provider-specific usage policies | W1 | PROPOSED_MVP |
| [HC-SDK-075](specs/HC-SDK-075.md) | AI disclosure permission enforcement | W1 | PROPOSED_MVP |
| [HC-SDK-076](specs/HC-SDK-076.md) | GPS and sensitive data protection | W1 | PROPOSED_MVP |
| [HC-SDK-077](specs/HC-SDK-077.md) | Data retention enforcement | W1 | PROPOSED_MVP |
| [HC-SDK-078](specs/HC-SDK-078.md) | User data deletion | W1 | PROPOSED_MVP |
| [HC-SDK-079](specs/HC-SDK-079.md) | Consent revocation enforcement | W1 | PROPOSED_MVP |
| [HC-SDK-080](specs/HC-SDK-080.md) | Audit logging | W1 | PROPOSED_MVP |
| [HC-SDK-081](specs/HC-SDK-081.md) | Data portability | W1 | PROPOSED_MVP |
| [HC-SDK-082](specs/HC-SDK-082.md) | Fail-closed data access policy | W1 | PROPOSED_MVP |

## Developer experience — 13

| ID | Feature | Proposed wave | Disposition |
|---|---|---|---|
| [HC-SDK-083](specs/HC-SDK-083.md) | Standard provider adapter interface | W1 | PROPOSED_MVP |
| [HC-SDK-084](specs/HC-SDK-084.md) | SDK configuration and initialization | W1 | PROPOSED_MVP |
| [HC-SDK-085](specs/HC-SDK-085.md) | Typed data contracts | W1 | PROPOSED_MVP |
| [HC-SDK-086](specs/HC-SDK-086.md) | SDK error handling | W1 | PROPOSED_MVP |
| [HC-SDK-087](specs/HC-SDK-087.md) | Provider capability registry | W1 | PROPOSED_MVP |
| [HC-SDK-088](specs/HC-SDK-088.md) | Synthetic provider simulator | W1 | PROPOSED_MVP |
| [HC-SDK-089](specs/HC-SDK-089.md) | Developer documentation | W2 | PROPOSED_MVP |
| [HC-SDK-090](specs/HC-SDK-090.md) | Sample applications | W2 | PROPOSED_MVP |
| [HC-SDK-091](specs/HC-SDK-091.md) | SDK versioning | W1 | PROPOSED_MVP |
| [HC-SDK-092](specs/HC-SDK-092.md) | Provider contract testing | W1 | PROPOSED_MVP |
| [HC-SDK-093](specs/HC-SDK-093.md) | SDK observability | W1 | PROPOSED_MVP |
| [HC-SDK-094](specs/HC-SDK-094.md) | Extensible provider registration | W1 | PROPOSED_MVP |
| [HC-SDK-095](specs/HC-SDK-095.md) | Backward compatibility | W2 | PROPOSED_MVP |

See [machine-readable traceability](../../planning/traceability.csv), [dependency order](../../planning/topological-order.txt) and [master plan](../governance/master-plan.md). All 95 specs have requirement, acceptance criteria, test group, evidence, risk and decision references.
