# Synchronization (HC-SDK-051..060)

`SyncEngine(sdk, sink, checkpoints)` runs consumer-invoked synchronizations. There is no scheduler and no database
inside the SDK: you provide a `RecordSink` (durable persistence returning a `DurableAck`) and a `CheckpointStore`
(atomic compare-and-set).

Per page: authorize → read (bounded retry, honours Retry-After) → quality check → skip exact duplicates → surface
identity conflicts and cross-source duplicate candidates → persist → validate the ack → re-check revocation and
cancellation → advance the checkpoint. Any failure before the compare-and-set leaves the checkpoint unchanged and the
batch is replayed idempotently. `SyncResult` reports counts and stable codes only.

- `run(ctx, query, mode=MANUAL|INITIAL|...)` — adapter synchronization with resumable checkpoints.
- `import_files(ctx, [bytes | path], root=..., mapping=...)` — offline files, one checkpoint per file fingerprint.
- Deduplication is exact for replays and conservative (candidates only) across sources; nothing is merged.
- Conflicts are recorded; resolution by source priority requires explicit consumer opt-in per source.
