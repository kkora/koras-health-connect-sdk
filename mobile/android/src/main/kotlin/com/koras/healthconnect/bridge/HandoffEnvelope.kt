@file:Suppress("PropertyName", "ConstructorParameterNaming") // JSON field names of the shared contract

package com.koras.healthconnect.bridge

import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.UUID
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec
import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

/** Mirrors schemas/v1/native-handoff.schema.json (handoff_version "1.1"). */
@Serializable
data class PermissionGrant(val native_type: String, val granted: Boolean)

@Serializable
data class NativeRecord(
    val native_type: String,
    val source_record_id: String,
    val source_version: String? = null,
    val start: String,
    val end: String? = null,
    val value: Double? = null,
    val unit: String? = null,
    val duration_seconds: Double? = null,
    /** Package name of the app that wrote the record. The receiver refuses records without one. */
    val source_origin: String,
)

/** Who the envelope is for. Issued by the consumer backend together with the handoff key. */
data class HandoffScope(val tenantId: String, val subjectId: String, val consentGrantId: String)

@Serializable
data class NativeHandoffEnvelope(
    val handoff_version: String = HANDOFF_VERSION,
    /** Unique per envelope: the receiver rejects replays. */
    val envelope_id: String = UUID.randomUUID().toString(),
    val platform: String,
    val tenant_id: String,
    val subject_id: String,
    val consent_grant_id: String,
    val created_at: String,
    val device_supported: Boolean,
    val bridge_version: String = BRIDGE_VERSION,
    val permissions: List<PermissionGrant>,
    val records: List<NativeRecord> = emptyList(),
    val deleted_record_ids: List<String> = emptyList(),
    val change_token_expired: Boolean = false,
    val next_page_token: String? = null,
) {
    companion object {
        const val HANDOFF_VERSION = "1.1"
        const val BRIDGE_VERSION = "0.2.0"
        const val MAX_RECORDS = 10_000
    }
}

/** ISO 8601 with an explicit offset ("Z" when the source recorded none). */
internal fun Instant.toHandoffTimestamp(offset: ZoneOffset?): String =
    DateTimeFormatter.ISO_OFFSET_DATE_TIME.format(atOffset(offset ?: ZoneOffset.UTC))

/** The exact bytes to send plus their signature. Send [payload] unchanged: re-encoding breaks the signature. */
class SignedHandoff(val payload: ByteArray, val signature: String)

object HandoffSigner {
    const val MAX_PAYLOAD_BYTES = 8 * 1024 * 1024
    private const val MIN_KEY_BYTES = 32

    // encodeDefaults: without it handoff_version and envelope_id would be left out of the payload.
    @OptIn(ExperimentalSerializationApi::class)
    private val json = Json {
        encodeDefaults = true
        explicitNulls = false
    }

    /** HMAC-SHA256 (lower-case hex) over the exact JSON bytes sent to the consumer backend. */
    fun sign(payload: ByteArray, key: ByteArray): String {
        require(key.size >= MIN_KEY_BYTES) { "handoff key must be at least $MIN_KEY_BYTES bytes" }
        val mac = Mac.getInstance("HmacSHA256").apply { init(SecretKeySpec(key, "HmacSHA256")) }
        return mac.doFinal(payload).joinToString("") { "%02x".format(it) }
    }

    /** Encodes and signs. Throws [IllegalArgumentException] for NaN or infinite values and for oversized envelopes. */
    fun seal(envelope: NativeHandoffEnvelope, key: ByteArray): SignedHandoff {
        require(envelope.records.size <= NativeHandoffEnvelope.MAX_RECORDS) { "too many records" }
        require(envelope.deleted_record_ids.size <= NativeHandoffEnvelope.MAX_RECORDS) { "too many deletions" }
        val payload = json.encodeToString(NativeHandoffEnvelope.serializer(), envelope).toByteArray()
        require(payload.size <= MAX_PAYLOAD_BYTES) { "payload too large" }
        return SignedHandoff(payload, sign(payload, key))
    }

    /**
     * Builds the envelopes for one page. A page of heart-rate series can exceed the per-envelope record limit, so it
     * may need several. Deletions, the resync flag and the page token travel in the last one: a backend that stops
     * part-way never sees a token for records it has not received.
     */
    fun envelopes(
        platform: String,
        scope: HandoffScope,
        permissions: List<PermissionGrant>,
        page: BridgePage,
        now: Instant = Instant.now(),
        maxRecords: Int = NativeHandoffEnvelope.MAX_RECORDS,
        deviceSupported: Boolean = true,
    ): List<NativeHandoffEnvelope> {
        val chunks = page.records.chunked(maxRecords).ifEmpty { listOf(emptyList()) }
        return chunks.mapIndexed { index, records ->
            val last = index == chunks.lastIndex
            NativeHandoffEnvelope(
                platform = platform,
                tenant_id = scope.tenantId,
                subject_id = scope.subjectId,
                consent_grant_id = scope.consentGrantId,
                created_at = now.toHandoffTimestamp(null),
                device_supported = deviceSupported,
                permissions = permissions,
                records = records,
                deleted_record_ids = if (last) page.deletedRecordIds else emptyList(),
                change_token_expired = last && page.resyncRequired,
                next_page_token = if (last) page.nextPageToken else null,
            )
        }
    }
}
