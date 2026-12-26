package com.koras.healthconnect.bridge

import android.content.Context
import android.os.RemoteException
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.HealthConnectFeatures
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

        /**
         * Health Connect refused although the type is granted, and the app has no background permission. Read again
         * while the app is in the foreground. Change tracking can continue: do not start it again.
         */
        BACKGROUND_NOT_ALLOWED,
        SERVICE_UNAVAILABLE,
        INVALID_REQUEST,

        /** Anything else Health Connect reports, including its rate limit. Retry later. */
        SERVICE_FAILED,
    }
}

/** The two extra permissions that widen every read. The bridge checks them but never requests them. */
data class ReadScopes(
    /** Records from more than 30 days before the first grant. */
    val history: ScopeState,
    /** Reads while the app is not in the foreground. */
    val background: ScopeState,
)

enum class ScopeState {
    GRANTED,
    NOT_GRANTED,

    /** This version of Health Connect does not offer it. */
    UNSUPPORTED,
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

    /** Change tracking was never started for this type, or it ended. */
    NOT_TRACKED,

    /** The allowed sources, the user or the consent grant are not those that change tracking was started with. */
    SELECTION_CHANGED,

    /** The change token is too old, or Health Connect no longer accepts it. */
    TRACKING_EXPIRED,
}

/** One page of records or changes. */
data class BridgePage(
    val records: List<NativeRecord> = emptyList(),
    val deletedRecordIds: List<String> = emptyList(),
    /** Continues this read. */
    val nextPageToken: String? = null,
    /** Changes were missed. Start tracking again, then read the window and replace what you stored for it. */
    val resyncRequired: Boolean = false,
    /** Changed records kept on the device because of who wrote them. */
    val excludedByOrigin: Int = 0,
    /** The window starts before the 30 days that Health Connect serves without the history permission. */
    val historyMayBeTruncated: Boolean = false,
    val status: ReadStatus = ReadStatus.READ,
)

/**
 * Reads only granted types from allowed origins, read-only, and never uploads anything itself. It never assumes the
 * background or history permission: see [scopes], [BridgePage.historyMayBeTruncated] and
 * [HealthConnectBridgeException.Reason.BACKGROUND_NOT_ALLOWED].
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

    /** Whether reads can reach further back, or run in the background. Check before you schedule a background sync. */
    suspend fun scopes(): ReadScopes {
        val granted = guarded { client.permissionController.getGrantedPermissions() }
        fun state(feature: Int, permission: String) = when {
            client.features.getFeatureStatus(feature) != HealthConnectFeatures.FEATURE_STATUS_AVAILABLE -> ScopeState.UNSUPPORTED
            permission in granted -> ScopeState.GRANTED
            else -> ScopeState.NOT_GRANTED
        }
        return ReadScopes(
            history = state(
                HealthConnectFeatures.FEATURE_READ_HEALTH_DATA_HISTORY, HealthPermission.PERMISSION_READ_HEALTH_DATA_HISTORY,
            ),
            background = state(HealthConnectFeatures.FEATURE_READ_HEALTH_DATA_IN_BACKGROUND, READ_IN_BACKGROUND),
        )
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
        val response = reading(readPermission(type)) {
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

    /**
     * Starts change tracking for the granted types, one token per type, so that losing one permission does not stop the
     * others. If [previous] belongs to the same connection and sources, its types that are not in [types] continue, and
     * the IDs of records delivered earlier are kept, so that their deletion is still reported. Pass it when you have it.
     *
     * Next read the window with [readPage] and pass each page to [ChangeTracking.remember], then call [changes]. In that
     * order nothing is missed in between. Check [ChangeTracking.types]: refused types are not tracked, and none is
     * without an allowed source.
     */
    suspend fun startTracking(
        connection: HandoffScope,
        types: Collection<BridgeType> = BridgeType.entries,
        previous: ChangeTracking? = null,
    ): ChangeTracking {
        val selection = ChangeTracking.selection(connection, origins)
        var tracking = previous?.takeIf { it.matches(selection) } ?: ChangeTracking.empty(selection)
        types.forEach { tracking = tracking.stop(it) }
        if (origins.allowed.isEmpty()) return tracking
        val granted = guarded { client.permissionController.getGrantedPermissions() }
        // Android does not document whether the phone's own identifier works in this filter. If it did not, changes
        // would be missed silently, so it is left out in that case. changes() checks every record's origin anyway.
        val filter = if (origins.nativePhone == null) origins.allowed.map(::DataOrigin).toSet() else emptySet()
        for (type in types.toSet().filter { readPermission(it) in granted }) {
            val request = ChangesTokenRequest(recordTypes = setOf(type.recordClass), dataOriginFilters = filter)
            val now = clock.instant()
            tracking = tracking.start(type, reading(readPermission(type)) { client.getChangesToken(request) }, now)
        }
        return tracking
    }

    /**
     * Reads one page of changes of one type. Deletions are reported only for records that were handed over before.
     * [BridgePage.status] says why a page is empty. Tracking of the type ends when its token expires or its permission
     * is missing: call [startTracking] and read the window again.
     */
    suspend fun changes(connection: HandoffScope, tracking: ChangeTracking, type: BridgeType): TrackedChanges {
        fun stopped(status: ReadStatus, resync: Boolean = false, next: ChangeTracking = tracking) =
            TrackedChanges(BridgePage(status = status, resyncRequired = resync), next)
        if (origins.allowed.isEmpty()) return stopped(ReadStatus.NO_SOURCE_ALLOWED)
        if (!tracking.matches(ChangeTracking.selection(connection, origins))) {
            return stopped(ReadStatus.SELECTION_CHANGED, resync = true)
        }
        val granted = guarded { client.permissionController.getGrantedPermissions() }
        if (readPermission(type) !in granted) {
            return stopped(ReadStatus.PERMISSION_DENIED, next = tracking.stop(type))
        }
        val token = tracking.token(type) ?: return stopped(ReadStatus.NOT_TRACKED, resync = true)
        // Health Connect drops changes after 30 days. For a token it returned with a page of changes, it may not report
        // that, and the missing deletions would look like none. So the age is checked here. A clock set back counts too.
        val now = clock.instant()
        val tooOld = Duration.between(tracking.upToDateAt(type), now) !in CLOCK_TOLERANCE.negated()..MAX_TRACKING_AGE
        val response = if (tooOld) null else reading(readPermission(type)) { client.getChanges(token) }
        if (response == null || response.changesTokenExpired) {
            return stopped(ReadStatus.TRACKING_EXPIRED, resync = true, next = tracking.stop(type))
        }
        val upserted = response.changes.filterIsInstance<UpsertionChange>().map { it.record }.filter(type.recordClass::isInstance)
        val (allowed, refused) = upserted.partition(::isAllowed)
        val mapped = allowed.associateWith { map(it, granted) }
        val records = mapped.values.flatten()
        // A delivered record can stop being usable, for example when a run is changed to a ride. The old one must go.
        val unusable = mapped.filterValues { it.isEmpty() }.keys.map { it.metadata.id }
        val deleted = response.changes.filterIsInstance<DeletionChange>().map { it.recordId }
        // An app can delete a record and write it again under the same ID. Health Connect then lists the ID both ways
        // and always puts deletions last, but it looks up added records when asked. A record it returned still exists.
        val live = allowed.map { it.metadata.id }.toSet() - unusable.toSet()
        val page = BridgePage(
            records = records,
            deletedRecordIds = (unusable + deleted).distinct().filter { it !in live && tracking.isDelivered(type, it) },
            excludedByOrigin = refused.size,
        )
        return TrackedChanges(page, tracking.advance(type, response.nextChangesToken, page, now.takeIf { !response.hasMore }), response.hasMore)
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
            val response = reading(READ_DISTANCE) {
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

    /** [guarded], but tells a read refused in the background from a missing [permission]: the remedies differ. */
    private suspend inline fun <T> reading(permission: String, call: () -> T): T = try {
        guarded(call)
    } catch (error: HealthConnectBridgeException) {
        if (error.reason != HealthConnectBridgeException.Reason.PERMISSION_DENIED) throw error
        val granted = guarded { client.permissionController.getGrantedPermissions() }
        if (permission !in granted || READ_IN_BACKGROUND in granted) throw error
        throw HealthConnectBridgeException(HealthConnectBridgeException.Reason.BACKGROUND_NOT_ALLOWED)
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
        private val MAX_TRACKING_AGE: Duration = Duration.ofDays(29)
        private val CLOCK_TOLERANCE: Duration = Duration.ofDays(1)
        private const val READ_IN_BACKGROUND = HealthPermission.PERMISSION_READ_HEALTH_DATA_IN_BACKGROUND
        private val DISTANCE_MARGIN: Duration = Duration.ofDays(1)
        private val READ_DISTANCE = HealthPermission.getReadPermission(DistanceRecord::class)

        fun availability(context: Context): Availability = availability(HealthConnectClient.getSdkStatus(context))

        internal fun availability(sdkStatus: Int): Availability = when (sdkStatus) {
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
