package com.koras.healthconnect.bridge.samsung

import com.koras.healthconnect.bridge.BridgePage
import com.koras.healthconnect.bridge.NativeRecord
import com.koras.healthconnect.bridge.OriginPolicy
import com.koras.healthconnect.bridge.PermissionGrant
import com.koras.healthconnect.bridge.ReadStatus
import com.koras.healthconnect.bridge.toHandoffTimestamp
import java.time.Duration
import java.time.Instant
import java.time.ZoneOffset

/** Samsung Health types of the handoff contract. */
enum class SamsungType(val nativeType: String, internal val unit: String) {
    HEART_RATE("heart_rate", "bpm"),
    STEPS("steps", "count"),
    RUNNING("exercise.running", "m"),
}

/** One reading, already in the unit of its [type]. [originPackage] stays null if the vendor SDK does not name it. */
data class SamsungReading(
    val type: SamsungType,
    val id: String,
    val start: Instant,
    val end: Instant?,
    val offset: ZoneOffset?,
    val value: Double?,
    val originPackage: String?,
)

/** One page from the vendor SDK. [nextPageToken] is null only when nothing is left to read. */
data class SamsungReadings(val readings: List<SamsungReading>, val nextPageToken: String?)

/**
 * The only place that touches Samsung's SDK, and **not implemented here**. The Samsung Health Data SDK is not bundled:
 * it is downloaded from Samsung, its licence and redistribution terms are unverified, and without partner approval it
 * works only in developer mode. An app that holds the licence implements this interface, read-only.
 */
interface SamsungHealthReader {
    fun deviceSupported(): Boolean

    suspend fun grantedTypes(): Set<SamsungType>

    suspend fun read(type: SamsungType, start: Instant, end: Instant, limit: Int, pageToken: String?): SamsungReadings
}

/** Vendor-neutral rules around a [SamsungHealthReader]: permission, bounds, origin policy and mapping. */
class SamsungHealthBridge(private val reader: SamsungHealthReader, private val origins: OriginPolicy) {
    fun deviceSupported(): Boolean = reader.deviceSupported()

    suspend fun permissions(): List<PermissionGrant> {
        val granted = if (deviceSupported()) reader.grantedTypes() else emptySet()
        return SamsungType.entries.map { PermissionGrant(it.nativeType, it in granted) }
    }

    /** Unsupported device, missing permission or an empty allowlist all yield an empty page. */
    suspend fun readPage(
        type: SamsungType,
        start: Instant,
        end: Instant,
        limit: Int = 500,
        pageToken: String? = null,
    ): BridgePage {
        require(start < end) { "the read window must be bounded and not empty" }
        require(limit in 1..MAX_LIMIT) { "limit must be between 1 and $MAX_LIMIT" }
        if (!deviceSupported()) return BridgePage(status = ReadStatus.DEVICE_UNSUPPORTED)
        if (type !in reader.grantedTypes()) return BridgePage(status = ReadStatus.PERMISSION_DENIED)
        if (origins.allowed.isEmpty()) return BridgePage(status = ReadStatus.NO_SOURCE_ALLOWED)
        val page = reader.read(type, start, end, limit, pageToken)
        val readings = page.readings.filter { it.type == type }
        val records = readings.mapNotNull(::map)
        return BridgePage(records = records, nextPageToken = page.nextPageToken, excludedByOrigin = readings.size - records.size)
    }

    private fun map(reading: SamsungReading): NativeRecord? {
        val origin = reading.originPackage?.takeIf { origins.decide(it) == OriginPolicy.Decision.ALLOWED } ?: return null
        return NativeRecord(
            native_type = reading.type.nativeType,
            source_record_id = reading.id,
            start = reading.start.toHandoffTimestamp(reading.offset),
            end = reading.end?.toHandoffTimestamp(reading.offset),
            value = reading.value,
            unit = reading.type.unit.takeIf { reading.value != null },
            duration_seconds = reading.end?.takeIf { reading.type == SamsungType.RUNNING }
                ?.let { Duration.between(reading.start, it).toMillis() / 1000.0 },
            source_origin = origin,
        )
    }

    companion object {
        const val PLATFORM = "samsung_health"
        const val MAX_LIMIT = 1_000
    }
}
