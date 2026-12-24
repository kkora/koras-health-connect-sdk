# ADR-008 — Checkpoint advancement only after durable acknowledgment

Status: Accepted (local engineering).

The sync engine hands each validated, policy-filtered batch to a consumer `RecordSink`. The sink returns a
`DurableAck`. The checkpoint advances (compare-and-set on the consumer `CheckpointStore`) only if the ack is
successful, refers to the same batch and scope, and accepts exactly the batch's record IDs. Any exception, timeout,
mismatch, cancellation or revocation leaves the checkpoint unchanged, so the batch is replayed; idempotent record IDs
and the scoped dedup index make replay safe. The SDK contains no scheduler and no database; `InMemoryCheckpointStore`
and `InMemoryRecordSink` are reference/test implementations only.
