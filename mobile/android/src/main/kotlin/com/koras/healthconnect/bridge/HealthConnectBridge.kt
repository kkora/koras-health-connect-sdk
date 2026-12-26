package com.koras.healthconnect.bridge

import android.content.Context
import android.os.RemoteException
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.changes.DeletionChange
import androidx.health.connect.client.changes.UpsertionChange
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.DistanceRecord
import androidx.health.connect.client.records.ExerciseSessionRecord
import androidx.health.connect.client.records.Record
import androidx.health.connect.client.records.metadata.DataOrigin
import androidx.health.connect.client.request.ChangesTokenRequest
import androidx.health.connect.client.request.ReadRecordsRequest
import androidx.health.connect.client.time.TimeRangeFilter
import java.io.IOException
import java.time.Clock
import java.time.Duration
import java.time.Instant
import kotlin.coroutines.cancellation.CancellationException

enum class Availability { AVAILABLE, UPDATE_REQUIRED, UNAVAILABLE }

/** Failures carry a reason only. Platform messages are dropped because they may describe the user's data. */
class HealthConnectBridgeException(val reason: Reason) : Exception(reason.name) {
    enum class Reason {
        PERMISSION_DENIED,
        SERVICE_UNAVAILABLE,
        INVALID_REQUEST,

        /** Anything else Health Connect reports, including its rate limit. Retry later. */
        SERVICE_FAILED,
    }
}

/** Says what an empty page means. */
enum class ReadStatus {
    /** The read took place. No records means there are none from the allowed sources in the window. */
    READ,
    PERMISSION_DENIED,

    /** No writing app is allowed and the phone's own data was not chosen, so nothing was read. */
    NO_SOURCE_ALLOWED,

    /** Nothing was found, only the phone's own data is allowed, and the phone does not list this type. */
    NOT_PROVIDED_BY_PHONE,
    DEVICE_UNSUPPORTED,
}

/** One page of records or changes. */
data class BridgePage(
    val records: List<NativeRecord> = emptyList(),
    val deletedRecordIds: List<String> = emptyList(),
    /** Continues this read. */
    val nextPageToken: String? = null,
    /** The change token expired. Get a new token first, then read the window again, then follow the new token. */
    val resyncRequired: Boolean = false,
    /** Changed records kept on the device because of who wrote them. */
    val excludedByOrigin: Int = 0,
    /** The window starts before the 30 days that Health Connect serves without the history permission. */
    val historyMayBeTruncated: Boolean = false,
    val status: ReadStatus = ReadStatus.READ,
)

/** A page of changes plus the token for the next call. Keep [nextToken] on the device until the page is delivered. */
data class ChangesPage(val page: BridgePage, val nextToken: String?, val hasMore: Boolean)

/**
 * Reads only granted types from allowed origins, read-only, and never uploads anything itself. It never assumes the
 * background or history permission: a read without them is limited by the platform and reported as such.
 */
class HealthConnectBridge(
    private val client: HealthConnectClient,
    private val origins: OriginPolicy,
    private val clock: Clock = Clock.systemUTC(),
) {
    /** One grant per type. Denied, revoked and never-requested types all report `granted = false`. */
    suspend fun permissions(types: Collection<BridgeType> = BridgeType.entries): List<PermissionGrant> {
        val granted = guarded { client.permissionController.getGrantedPermissions() }
        return types.map { PermissionGrant(it.nativeType, readPermission(it) in granted) }
    }

    /**
     * Reads one page. A type without permission yields an empty page: denied access is never an export. If the
     * permission disappears between pages the read fails instead, because an empty page would look like the end.
     */
    suspend fun readPage(
        type: BridgeType,
        start: Instant,
        end: Instant,
        pageSize: Int = 500,
        pageToken: String? = null,
    ): BridgePage {
        require(start < end) { "the read window must be bounded and not empty" }
        require(pageSize in 1..MAX_PAGE_SIZE) { "pageSize must be between 1 and $MAX_PAGE_SIZE" }
        val granted = guarded { client.permissionController.getGrantedPermissions() }
        if (readPermission(type) !in granted) {
            if (pageToken == null) return BridgePage(status = ReadStatus.PERMISSION_DENIED)
            throw HealthConnectBridgeException(HealthConnectBridgeException.Reason.PERMISSION_DENIED)
        }
        // An empty origin filter means "every app" to Health Connect, so an empty allowlist must not reach it.
        if (origins.allowed.isEmpty()) return BridgePage(status = ReadStatus.NO_SOURCE_ALLOWED)
        val response = guarded {
            client.readRecords(
                ReadRecordsRequest(
                    recordType = type.recordClass,
                    timeRangeFilter = TimeRangeFilter.between(start, end),
                    dataOriginFilter = origins.allowed.map(::DataOrigin).toSet(),
                    ascendingOrder = true,
                    pageSize = pageSize,
                    pageToken = pageToken,
                ),
            )
        }
        val (allowed, refused) = response.records.partition(::isAllowed)
        return BridgePage(
            records = allowed.flatMap { map(it, granted) },
            nextPageToken = response.pageToken?.takeIf(String::isNotEmpty),
            excludedByOrigin = refused.size,
            historyMayBeTruncated = start < clock.instant().minus(DEFAULT_HISTORY) &&
                HealthPermission.PERMISSION_READ_HEALTH_DATA_HISTORY !in granted,
            status = if (response.records.isEmpty() && pageToken == null && phoneLacks(type)) {
                ReadStatus.NOT_PROVIDED_BY_PHONE
            } else {
                ReadStatus.READ
            },
        )
    }

    /** Starts change tracking for the granted types, or returns null if none is granted. */
    suspend fun changesToken(types: Collection<BridgeType> = BridgeType.entries): String? {
        val granted = guarded { client.permissionController.getGrantedPermissions() }
        val readable = types.filter { readPermission(it) in granted }.map { it.recordClass }.toSet()
        if (readable.isEmpty()) return null
        return guarded { client.getChangesToken(ChangesTokenRequest(recordTypes = readable)) }
    }

    /** Reads one page of changes. An expired token gives `resyncRequired` and no next token. */
    suspend fun changes(token: String): ChangesPage {
        val response = guarded { client.getChanges(token) }
        if (response.changesTokenExpired) {
            return ChangesPage(BridgePage(resyncRequired = true), nextToken = null, hasMore = false)
        }
        val granted = guarded { client.permissionController.getGrantedPermissions() }
        val (allowed, refused) = response.changes.filterIsInstance<UpsertionChange>().map { it.record }.partition(::isAllowed)
        return ChangesPage(
            page = BridgePage(
                records = allowed.flatMap { map(it, granted) },
                deletedRecordIds = response.changes.filterIsInstance<DeletionChange>().map { it.recordId },
                excludedByOrigin = refused.size,
            ),
            nextToken = response.nextChangesToken,
            hasMore = response.hasMore,
        )
    }

    /** True if only the phone itself is allowed and it does not list [type] among the types it provides. */
    private fun phoneLacks(type: BridgeType): Boolean =
        origins.nativePhone?.let { origins.allowed == setOf(it.packageName) && type !in it.types } ?: false

    private fun isAllowed(record: Record): Boolean =
        origins.decide(record.metadata.dataOrigin.packageName) == OriginPolicy.Decision.ALLOWED

    private suspend fun map(record: Record, granted: Set<String>): List<NativeRecord> {
        val needsDistance = record is ExerciseSessionRecord && HealthConnectMapper.isRunning(record)
        val distance = if (needsDistance && READ_DISTANCE in granted) sessionDistance(record) else null
        return HealthConnectMapper.map(record, distance)
            .map { it.copy(source_origin = origins.handoffOrigin(it.source_origin)) }
    }

    /**
     * A session has no distance of its own, so the same app's distance records inside it are summed. `aggregate()`
     * is not used: for activity data it follows the user's app-priority list and returned nothing for an app outside
     * that list. The distance is unknown if records overlap (a stretch could count twice) or cross the start or end of
     * the session (only part of them belongs to it). The search is wider than the session to find those.
     */
    private suspend fun sessionDistance(session: ExerciseSessionRecord): Double? {
        val parts = mutableListOf<DistanceRecord>()
        var token: String? = null
        do {
            val response = guarded {
                client.readRecords(
                    ReadRecordsRequest(
                        recordType = DistanceRecord::class,
                        timeRangeFilter = TimeRangeFilter.between(
                            session.startTime.minus(DISTANCE_MARGIN), session.endTime.plus(DISTANCE_MARGIN),
                        ),
                        dataOriginFilter = setOf(session.metadata.dataOrigin),
                        ascendingOrder = true,
                        pageSize = MAX_PAGE_SIZE,
                        pageToken = token,
                    ),
                )
            }
            parts += response.records.filter { it.startTime < session.endTime && it.endTime > session.startTime }
            token = response.pageToken?.takeIf(String::isNotEmpty)
        } while (token != null)
        parts.sortBy { it.startTime }
        val overlapping = parts.zipWithNext().any { (first, second) -> second.startTime < first.endTime }
        val crossing = parts.any { it.startTime < session.startTime || it.endTime > session.endTime }
        return if (parts.isEmpty() || overlapping || crossing) null else parts.sumOf { it.distance.inMeters }
    }

    private inline fun <T> guarded(call: () -> T): T = try {
        call()
    } catch (cancelled: CancellationException) { // an IllegalStateException too, so it has to come first
        throw cancelled
    } catch (_: SecurityException) { // permission revoked between the check and the call
        throw HealthConnectBridgeException(HealthConnectBridgeException.Reason.PERMISSION_DENIED)
    } catch (_: RemoteException) {
        throw HealthConnectBridgeException(HealthConnectBridgeException.Reason.SERVICE_UNAVAILABLE)
    } catch (_: IOException) {
        throw HealthConnectBridgeException(HealthConnectBridgeException.Reason.SERVICE_UNAVAILABLE)
    } catch (_: IllegalArgumentException) {
        throw HealthConnectBridgeException(HealthConnectBridgeException.Reason.INVALID_REQUEST)
    } catch (_: IllegalStateException) { // how the client reports rate limits and internal errors
        throw HealthConnectBridgeException(HealthConnectBridgeException.Reason.SERVICE_FAILED)
    }

    companion object {
        const val PLATFORM = "android_health_connect"
        const val MAX_PAGE_SIZE = 1_000
        private val DEFAULT_HISTORY: Duration = Duration.ofDays(30)
        private val DISTANCE_MARGIN: Duration = Duration.ofDays(1)
        private val READ_DISTANCE = HealthPermission.getReadPermission(DistanceRecord::class)

        fun availability(context: Context): Availability = when (HealthConnectClient.getSdkStatus(context)) {
            HealthConnectClient.SDK_AVAILABLE -> Availability.AVAILABLE
            HealthConnectClient.SDK_UNAVAILABLE_PROVIDER_UPDATE_REQUIRED -> Availability.UPDATE_REQUIRED
            else -> Availability.UNAVAILABLE
        }

        /** Null when Health Connect is missing or outdated: no client, no reads. */
        fun create(context: Context, origins: OriginPolicy): HealthConnectBridge? =
            if (availability(context) != Availability.AVAILABLE) null
            else HealthConnectBridge(HealthConnectClient.getOrCreate(context), origins)

        fun readPermission(type: BridgeType): String = HealthPermission.getReadPermission(type.recordClass)

        /** Everything to request for [types], and nothing more. Running also needs distance. */
        fun permissionsToRequest(types: Collection<BridgeType>): Set<String> =
            types.map(::readPermission).toSet() + if (BridgeType.RUNNING in types) setOf(READ_DISTANCE) else emptySet()
    }
}
