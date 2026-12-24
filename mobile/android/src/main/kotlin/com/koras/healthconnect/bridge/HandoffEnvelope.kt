package com.koras.healthconnect.bridge

import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec
import kotlinx.serialization.Serializable

/** Mirrors schemas/v1/native-handoff.schema.json (handoff_version "1.0"). */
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
)

@Serializable
data class NativeHandoffEnvelope(
    val handoff_version: String = "1.0",
    /** Unique per envelope (the receiver rejects replays). */
    val envelope_id: String = java.util.UUID.randomUUID().toString(),
    val platform: String,
    val tenant_id: String,
    val subject_id: String,
    val consent_grant_id: String,
    val created_at: String,
    val device_supported: Boolean,
    val bridge_version: String,
    val permissions: List<PermissionGrant>,
    val records: List<NativeRecord> = emptyList(),
    val deleted_record_ids: List<String> = emptyList(),
    val change_token_expired: Boolean = false,
    val next_page_token: String? = null,
)

object HandoffSigner {
    /** HMAC-SHA256 (hex) over the exact JSON bytes sent to the consumer backend; key provisioned by the backend. */
    fun sign(payload: ByteArray, key: ByteArray): String {
        val mac = Mac.getInstance("HmacSHA256").apply { init(SecretKeySpec(key, "HmacSHA256")) }
        return mac.doFinal(payload).joinToString("") { "%02x".format(it) }
    }
}
