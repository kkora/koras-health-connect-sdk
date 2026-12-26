package com.koras.healthconnect.bridge

import androidx.health.connect.client.changes.Change
import androidx.health.connect.client.changes.DeletionChange
import androidx.health.connect.client.changes.UpsertionChange
import androidx.health.connect.client.records.ExerciseSessionRecord
import androidx.health.connect.client.records.HeartRateRecord
import androidx.health.connect.client.records.Record
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.records.metadata.DataOrigin
import androidx.health.connect.client.records.metadata.Metadata
import androidx.health.connect.client.request.ChangesTokenRequest
import androidx.health.connect.client.request.ReadRecordsRequest
import androidx.health.connect.client.response.ChangesResponse
import androidx.health.connect.client.testing.FakeHealthConnectClient
import androidx.health.connect.client.testing.FakePermissionController
import androidx.health.connect.client.testing.stubs.stub
import androidx.health.connect.client.time.TimeRangeFilter
import java.time.Clock
import java.time.Duration
import java.time.Instant
import java.time.ZoneOffset
import kotlin.reflect.KClass
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue
import kotlinx.coroutines.test.runTest

/** Synthetic records in Google's fake client only. */
class ChangeTrackingTest {
    private val app = "com.example.synthetic.tracker"
    private val start = Instant.parse("2026-05-31T06:00:00Z")
    private val until = start.plusSeconds(86_400)
    private val clock = Clock.fixed(Instant.parse("2026-06-01T12:00:00Z"), ZoneOffset.UTC)
    private val controller = FakePermissionController(grantAll = false)
    private val client = FakeHealthConnectClient(app, clock, controller).apply { pageSizeGetChanges = 1 }
    private val service = UnfilteredChangesClient(client)
    private val me = HandoffScope("tenant", "subject", "grant")
    private val bridge = bridge(app)

    private fun bridge(vararg apps: String, native: NativePhoneSource? = null, clock: Clock = this.clock) =
        HealthConnectBridge(service, OriginPolicy(apps.toList(), native), clock)

    private fun later(days: Long) = bridge(app, clock = Clock.offset(clock, Duration.ofDays(days)))

    private fun grant(vararg types: BridgeType) =
        controller.replaceGrantedPermissions(HealthConnectBridge.permissionsToRequest(types.toList()))

    private fun steps(count: Long) = StepsRecord(start, null, start.plusSeconds(3600), null, count, Metadata.manualEntry())

    private suspend fun insert(record: Record, from: String = app): String {
        client.setPackageName(from)
        return client.insertRecords(listOf(record)).recordIdsList.single()
    }

    /** An app can delete only its own records. */
    private suspend fun delete(id: String, from: String = app) {
        client.setPackageName(from)
        client.deleteRecords(StepsRecord::class, listOf(id), emptyList())
    }

    /** Token, then window: what an app does first. */
    private suspend fun HealthConnectBridge.begin(type: BridgeType = BridgeType.STEPS): ChangeTracking =
        startTracking(me, listOf(type)).remember(type, readPage(type, start, until))

    private suspend fun HealthConnectBridge.follow(tracking: ChangeTracking, type: BridgeType = BridgeType.STEPS): Triple<List<NativeRecord>, List<String>, ChangeTracking> {
        val records = mutableListOf<NativeRecord>()
        val deleted = mutableListOf<String>()
        var current = tracking
        do {
            val result = changes(me, current, type)
            assertEquals(ReadStatus.READ, result.page.status)
            records += result.page.records
            deleted += result.page.deletedRecordIds
            current = result.tracking
        } while (result.hasMore)
        return Triple(records, deleted, current)
    }

    @Test
    fun onlyDeletionsOfDeliveredRecordsAreReported() = runTest {
        grant(BridgeType.STEPS)
        val before = insert(steps(1))
        val foreign = listOf("com.strava", "com.ouraring.oura", "com.garmin.android.apps.connectmobile", "com.unknown.app")
            .associateWith { insert(steps(9), it) }
        val tracking = bridge.begin()
        val added = insert(steps(2))
        val (records, none, next) = bridge.follow(tracking)
        assertEquals(listOf(2.0), records.map { it.value })
        assertTrue(none.isEmpty())
        foreign.forEach { (from, id) -> delete(id, from) }
        listOf(before, added).forEach { delete(it) }
        val (_, deleted, last) = bridge.follow(next)
        assertEquals(setOf(before, added), deleted.toSet())
        assertTrue(bridge.follow(last).second.isEmpty())
        // The old position still works, so a page whose delivery failed can be read again.
        assertEquals(setOf(before, added), bridge.follow(next).second.toSet())
    }

    @Test
    fun choosingThePhoneNeverReportsDeletionsInOtherApps() = runTest {
        grant(BridgeType.STEPS)
        val phoneId = "com.android.healthconnect.phone.synthetic0000"
        val phone = bridge(native = NativePhoneSource(phoneId, setOf(BridgeType.STEPS)))
        val own = insert(steps(1), phoneId)
        val other = insert(steps(2))
        val tracking = phone.begin()
        delete(own, phoneId)
        delete(other)
        assertEquals(listOf(own), phone.follow(tracking).second)
    }

    /** The deletion of a series names the record, while its samples were handed over as `<id>/<index>`. */
    @Test
    fun aSeriesIsDeletedByItsRecordId() = runTest {
        grant(BridgeType.HEART_RATE)
        val samples = listOf(HeartRateRecord.Sample(start, 61), HeartRateRecord.Sample(start.plusSeconds(60), 63))
        val id = insert(HeartRateRecord(start, null, start.plusSeconds(90), null, samples, Metadata.manualEntry()))
        val tracking = bridge.begin(BridgeType.HEART_RATE)
        client.deleteRecords(HeartRateRecord::class, listOf(id), emptyList())
        assertEquals(listOf(id), bridge.follow(tracking, BridgeType.HEART_RATE).second)
    }

    private suspend fun <T : Record> stored(type: KClass<T>): T =
        client.readRecords(ReadRecordsRequest(type, TimeRangeFilter.between(start, until))).records.single()

    private fun answer(vararg changes: Change, hasMore: Boolean = false) {
        client.overrides.getChanges = stub { ChangesResponse(changes.toList(), "next", hasMore, false) }
    }

    @Test
    fun aRunChangedToAnotherSportIsReportedAsDeleted() = runTest {
        grant(BridgeType.RUNNING)
        fun session(type: Int, meta: Metadata) = ExerciseSessionRecord(start, null, start.plusSeconds(1800), null, meta, type)
        val id = insert(session(ExerciseSessionRecord.EXERCISE_TYPE_RUNNING, Metadata.manualEntry()))
        val tracking = bridge.begin(BridgeType.RUNNING)
        val existing = stored(ExerciseSessionRecord::class).metadata
        answer(UpsertionChange(session(ExerciseSessionRecord.EXERCISE_TYPE_BIKING, existing)))
        assertEquals(listOf(id), bridge.changes(me, tracking, BridgeType.RUNNING).page.deletedRecordIds)
        val fresh = bridge.startTracking(me, listOf(BridgeType.RUNNING)) // never delivered, so nothing to delete
        assertTrue(bridge.changes(me, fresh, BridgeType.RUNNING).page.deletedRecordIds.isEmpty())
    }

    /** Health Connect lists such an ID as added and as deleted, in that order. */
    @Test
    fun aRecordWrittenAgainUnderTheSameIdIsNotLost() = runTest {
        grant(BridgeType.STEPS)
        val id = insert(steps(1))
        val tracking = bridge.begin()
        answer(UpsertionChange(stored(StepsRecord::class)), DeletionChange(id))
        val again = bridge.changes(me, tracking, BridgeType.STEPS)
        assertEquals(listOf(id), again.page.records.map { it.source_record_id })
        assertTrue(again.page.deletedRecordIds.isEmpty())
        answer(DeletionChange(id)) // its real deletion is still reported
        assertEquals(listOf(id), bridge.changes(me, again.tracking, BridgeType.STEPS).page.deletedRecordIds)
    }

    @Test
    fun recordsOfAnotherTypeAreIgnored() = runTest {
        grant(BridgeType.STEPS, BridgeType.HEART_RATE)
        val tracking = bridge.begin(BridgeType.HEART_RATE)
        val id = insert(steps(5))
        answer(UpsertionChange(stored(StepsRecord::class)), DeletionChange(id))
        val page = bridge.changes(me, tracking, BridgeType.HEART_RATE).page
        assertTrue(page.records.isEmpty() && page.deletedRecordIds.isEmpty())
    }

    @Test
    fun anExpiredTokenEndsTrackingUntilItIsStartedAgain() = runTest {
        grant(BridgeType.STEPS)
        val tracking = bridge.begin()
        client.expireToken(assertNotNull(tracking.token(BridgeType.STEPS)))
        val expired = bridge.changes(me, tracking, BridgeType.STEPS)
        assertEquals(BridgePage(status = ReadStatus.TRACKING_EXPIRED, resyncRequired = true), expired.page)
        assertEquals(ReadStatus.NOT_TRACKED, bridge.changes(me, expired.tracking, BridgeType.STEPS).page.status)
        val again = bridge.begin()
        insert(steps(3))
        assertEquals(listOf(3.0), bridge.follow(again).first.map { it.value })
    }

    /** Android drops changes after 30 days but does not always say so. The fake never does, like the real service. */
    @Test
    fun trackingThatIsTooOldIsNotTrusted() = runTest {
        grant(BridgeType.STEPS)
        delete(insert(steps(1)).also { insert(steps(2)) })
        val tracking = bridge.begin()
        assertEquals(ReadStatus.READ, later(29).changes(me, tracking, BridgeType.STEPS).page.status)
        for (days in listOf(30L, -2L)) { // a clock set back would hide the age
            val result = later(days).changes(me, tracking, BridgeType.STEPS)
            assertEquals(BridgePage(status = ReadStatus.TRACKING_EXPIRED, resyncRequired = true), result.page)
            assertTrue(result.tracking.types.isEmpty())
        }
        // A page that is not the last one leaves the position in the past, so it must not renew the age.
        answer(hasMore = true)
        val partial = later(20).changes(me, tracking, BridgeType.STEPS)
        assertTrue(partial.hasMore)
        assertEquals(ReadStatus.TRACKING_EXPIRED, later(40).changes(me, partial.tracking, BridgeType.STEPS).page.status)
        answer()
        val current = later(20).follow(tracking).third
        assertEquals(ReadStatus.READ, later(40).changes(me, current, BridgeType.STEPS).page.status)
    }

    @Test
    fun aDeletionIsReportedEvenIfTheDeliveryBeforeItWasNeverConfirmed() = runTest {
        grant(BridgeType.STEPS)
        val tracking = bridge.begin()
        val id = insert(steps(1))
        val sent = tracking.remember(BridgeType.STEPS, bridge.changes(me, tracking, BridgeType.STEPS).page)
        delete(id) // the app stopped after sending, so only `sent` was stored
        assertEquals(listOf(id), bridge.follow(assertNotNull(ChangeTracking.decode(sent.encode()))).second)
    }

    @Test
    fun restartingKeepsTheRecordsDeliveredBefore() = runTest {
        grant(BridgeType.STEPS)
        val id = insert(steps(1))
        val tracking = bridge.begin()
        grant()
        val stopped = bridge.changes(me, tracking, BridgeType.STEPS).tracking
        assertTrue(stopped.types.isEmpty())
        grant(BridgeType.STEPS)
        val restarted = bridge.startTracking(me, listOf(BridgeType.STEPS), stopped) // its window is not read again
        delete(id)
        assertEquals(listOf(id), bridge.follow(restarted).second)
        // Another connection must not inherit them.
        val other = HandoffScope("x", "subject", "grant")
        val foreign = bridge.startTracking(other, listOf(BridgeType.STEPS), stopped)
        assertTrue(!foreign.isDelivered(BridgeType.STEPS, id))
    }

    @Test
    fun aReadRefusedInTheBackgroundKeepsTracking() = runTest {
        grant(BridgeType.STEPS)
        val tracking = bridge.begin()
        client.overrides.getChanges = stub { throw SecurityException("in the background") }
        val error = assertFailsWith<HealthConnectBridgeException> { bridge.changes(me, tracking, BridgeType.STEPS) }
        assertEquals(HealthConnectBridgeException.Reason.BACKGROUND_NOT_ALLOWED, error.reason)
        client.overrides.getChanges = null
        assertEquals(ReadStatus.READ, bridge.changes(me, tracking, BridgeType.STEPS).page.status)
    }

    @Test
    fun losingOnePermissionStopsOnlyThatType() = runTest {
        grant(BridgeType.STEPS, BridgeType.HEART_RATE)
        val both = bridge.startTracking(me)
        assertEquals(setOf(BridgeType.STEPS, BridgeType.HEART_RATE), both.types) // granted types only
        grant(BridgeType.HEART_RATE)
        insert(steps(4))
        val denied = bridge.changes(me, both, BridgeType.STEPS)
        assertEquals(BridgePage(status = ReadStatus.PERMISSION_DENIED), denied.page)
        assertEquals(setOf(BridgeType.HEART_RATE), denied.tracking.types)
        assertEquals(ReadStatus.READ, bridge.changes(me, denied.tracking, BridgeType.HEART_RATE).page.status)
        grant(BridgeType.STEPS, BridgeType.HEART_RATE) // granted again: a fresh start is needed, nothing resumes by itself
        assertEquals(
            BridgePage(status = ReadStatus.NOT_TRACKED, resyncRequired = true), // the backend must learn about the gap
            bridge.changes(me, denied.tracking, BridgeType.STEPS).page,
        )
        val restarted = bridge.startTracking(me, listOf(BridgeType.STEPS), denied.tracking)
        assertEquals(both.types, restarted.types)
        client.overrides.getChanges = stub { grant(); throw SecurityException("the user") } // revoked at the last moment
        val error = assertFailsWith<HealthConnectBridgeException> { bridge.changes(me, restarted, BridgeType.STEPS) }
        assertEquals(HealthConnectBridgeException.Reason.PERMISSION_DENIED, error.reason)
    }

    @Test
    fun trackingBelongsToOneConnectionAndOneSetOfSources() = runTest {
        grant(BridgeType.STEPS)
        val id = insert(steps(1))
        val tracking = bridge.begin()
        delete(id)
        val others = listOf(HandoffScope("x", "subject", "grant"), HandoffScope("tenant", "x", "grant"), HandoffScope("tenant", "subject", "x"))
        for (other in others) {
            val result = bridge.changes(other, tracking, BridgeType.STEPS)
            assertEquals(BridgePage(status = ReadStatus.SELECTION_CHANGED, resyncRequired = true), result.page)
            assertTrue(bridge.startTracking(other, emptyList(), tracking).types.isEmpty()) // not carried over either
        }
        val phone = NativePhoneSource("com.android.healthconnect.phone.synthetic0000", setOf(BridgeType.STEPS))
        for (changed in listOf(bridge("com.unknown.app"), bridge(app, "com.unknown.app"), bridge(app, native = phone))) {
            assertEquals(ReadStatus.SELECTION_CHANGED, changed.changes(me, tracking, BridgeType.STEPS).page.status)
        }
        for (closed in listOf(bridge(), bridge("com.strava"))) {
            assertEquals(BridgePage(status = ReadStatus.NO_SOURCE_ALLOWED), closed.changes(me, tracking, BridgeType.STEPS).page)
            assertTrue(closed.startTracking(me).types.isEmpty())
        }
        assertEquals(listOf(id), bridge.follow(tracking).second) // the original selection still works
    }

    @Test
    fun theServiceIsAskedOnlyForAllowedApps() = runTest {
        grant(BridgeType.STEPS)
        bridge.startTracking(me)
        bridge(app, native = NativePhoneSource("com.android.healthconnect.phone.synthetic0000", emptySet())).startTracking(me)
        fun request(vararg apps: String) = ChangesTokenRequest(
            setOf(StepsRecord::class), apps.map { DataOrigin(it) }.toSet(),
        )
        // With the phone's own data the filter stays empty (see startTracking) and the bridge does the filtering.
        assertEquals(listOf(request(app), request()), service.requests)
    }

    @Test
    fun storedTrackingResumesAndRevealsNothingInLogs() = runTest {
        grant(BridgeType.STEPS)
        val id = insert(steps(1))
        val tracking = bridge.begin()
        val restored = assertNotNull(ChangeTracking.decode(tracking.encode()))
        delete(id)
        assertEquals(listOf(id), bridge.follow(restored).second)
        assertTrue(id !in tracking.toString() && assertNotNull(tracking.token(BridgeType.STEPS)) !in tracking.toString())
        assertTrue(app !in tracking.encode() && "subject" !in tracking.encode())
        for (bad in listOf("", "{}", "[]", tracking.encode().dropLast(3), tracking.encode().replace("\"version\":2", "\"version\":1"))) {
            assertNull(ChangeTracking.decode(bad))
        }
    }
}
