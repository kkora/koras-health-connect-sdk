# FIT format licensing review (HC-SDK-012)

Date: 2026-12-24. Status: **unresolved, so FIT decoding is excluded from the public changeset.**

This is an engineering reading of primary sources. It is not legal advice and does not resolve owner decision
SDK-D11.

## Primary sources

| Source | Location | Retrieved |
|---|---|---|
| FIT Protocol License Agreement, "Last updated: October 12, 2022" | `LICENSE.txt` in Garmin's official SDK repositories: https://github.com/garmin/fit-python-sdk/blob/main/LICENSE.txt (last changed in commit `d90077a781a6994194d91595640e8398563c1e77`, 2026-09-28) and the identical file in https://github.com/garmin/fit-java-sdk | 2026-12-24, read through the GitHub API |
| ANT+/FIT licensing page | https://www.thisisant.com/developer/ant/licensing/flexible-and-interoperable-data-transfer-fit-protocol-license | 2026-12-24 (search result; not relied on beyond the agreement text) |

## What the agreement says (quoted)

| Clause | Text | Effect on this repository |
|---|---|---|
| Definition | "Licensed Technology" means Garmin's FIT SDK "that includes documentation describing the FIT protocol and related source code files." | The protocol documentation itself is licensed technology, not only the SDK code. |
| §1 Grant | "…limited license to use the Licensed Technology for Licensee's internal business purposes, including to use the FIT protocol in any software created by Licensee…" | Use is granted for internal business purposes. Public redistribution is not granted. |
| §2(c) | Licensee shall not "…distribute, publish, transfer or otherwise make available the Licensed Technology, or any features or functionality of the Licensed Technology, to any third party…" | A public FIT decoder could be read as making FIT "functionality" available to third parties. |
| §2(d) | Licensee shall not "distribute the Licensed Technology or any derivatives thereof so that any part of it becomes subject to any license that requires … that others have the right to modify it" | This SDK is Apache-2.0, which grants modification rights. A decoder that counts as a "derivative" could not be distributed under it. |
| §4 | "…the Licensed Technology is Confidential Information of Garmin." There is an exception for information that "was or becomes generally known by the public". | Whether the publicly posted protocol documentation is still confidential is a legal question. |
| §9, §11(g) | Garmin may terminate on 30 days' notice, and may amend the agreement unilaterally. | Any rights are revocable, and the terms can change. |

## Assessment

The local decoder was written by this project from Garmin's protocol documentation, without copying SDK code,
binaries or sample files. Its message and field numbers come from the FIT profile.

Whether an independent implementation counts as a "derivative" or as "functionality of the Licensed Technology"
cannot be settled by an engineering review. It needs the owner's licence decision (SDK-D11) and, if needed,
counsel. Redistribution rights are therefore **unresolved**.

## What was done

- The FIT decoder, mapper, synthetic FIT encoder and FIT-specific tests were removed from the public branch,
  and its unpushed history was rewritten so that no pushed commit contains them.
- The complete implementation is kept on the **local-only** branch `local/fit-implementation` (commit
  `26163d7`). It must never be pushed while SDK-D11 is open.
- The public SDK still recognises a FIT file by its header signature and refuses it with `HC-VAL-003`
  (`reason: fit_licence_pending`). The `file.fit` source policy is DISABLED.
- The Wave 3 metric tests that used FIT fixtures now use a format-neutral JSON generator,
  `koras_health_connect.testing.fixtures.synthetic_workout_json`, so metric coverage is unchanged.
- HC-SDK-012 keeps its feature ID. Its status is BLOCKED_EXTERNAL_PERMISSION, and its tests prove the refusal
  path (`tests/unit/file_import/test_hc_sdk_012_fit_deferred.py`).

## Other formats and dependencies

| Item | Licence position | Decision |
|---|---|---|
| GPX 1.1 schema (Topografix) | Openly published interchange schema | Kept |
| TCX (Garmin Training Center Database XSD) and the Garmin TrackPointExtension namespace | Publicly hosted XML schemas with no licence agreement attached. The SDK only matches published element names and ships no schema files. | Kept; recorded as a residual review item for the owner (L-15) |
| `pydantic`, `pydantic-core`, `annotated-types`, `typing-extensions`, `typing-inspection` | MIT / PSF | Compatible with Apache-2.0 |
| `defusedxml` | PSF | Compatible |
| `tzdata` (Windows only) | Apache-2.0 | Compatible |
| `cryptography` (optional) | Apache-2.0 OR BSD-3-Clause | Compatible |

## Decision record

| Date | Decision | Status after decision |
| --- | --- | --- |
| 2026-12-24 | Owner decided to request written clarification from Garmin on public redistribution of an independent, Apache-2.0 FIT decoder (route for SDK-D11). | FIT stays excluded and BLOCKED_EXTERNAL_PERMISSION until a written answer is recorded here. |

## How to restore FIT support

Once SDK-D11 is resolved in writing, and any required terms are accepted by the owner, cherry-pick the FIT
commits from `local/fit-implementation`. Then re-enable `file.fit` with an approval evidence reference and move
HC-SDK-012 back to implementation.
