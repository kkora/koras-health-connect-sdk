package com.koras.healthconnect.bridge

import android.os.Build
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.records.DistanceRecord
import androidx.health.connect.client.records.ExerciseSessionRecord
import androidx.health.connect.client.records.HeartRateRecord
import androidx.health.connect.client.records.Record
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.records.metadata.Metadata
import androidx.health.connect.client.units.Length
import androidx.test.platform.app.InstrumentationRegistry
import java.time.Instant
import java.time.ZoneOffset
import java.time.temporal.ChronoUnit
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertIs
import kotlin.test.assertNotNull
import kotlin.test.assertTrue
import kotlinx.coroutines.runBlocking
import org.junit.Before

/**
 * Runs against the real Health Connect service, on an emulator only: it writes synthetic records and grants its own
 * test APK permissions, neither of which may happen on a person's phone.
 */
class HealthConnectDeviceTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val context = instrumentation.targetContext
    private val self = context.packageName
    private val start = Instant.now().truncatedTo(ChronoUnit.SECONDS).minusSeconds(7200)
    private val offset = ZoneOffset.ofHours(2)

    @Before
    fun emulatorOnly() {
        assertTrue(Build.HARDWARE == "ranchu", "emulator only")
    }

    private fun grant(vararg names: String) = names.forEach {
        instrumentation.uiAutomation.grantRuntimePermission(self, "android.permission.health.$it")
    }

    @Test
    fun readsChangesAndDeletionsFromTheRealService() = runBlocking {
        assertEquals(Availability.AVAILABLE, HealthConnectBridge.availability(context))
        val bridge = assertNotNull(HealthConnectBridge.create(context, OriginPolicy(listOf(self))))
        assertTrue(bridge.permissions().none { it.granted }, "a fresh install must have no health permission")
        assertEquals(ReadStatus.PERMISSION_DENIED, bridge.readPage(BridgeType.STEPS, start, Instant.now()).status)
        assertEquals(NativePhoneResult.PermissionRequired, NativePhoneSource.resolve(context))

        listOf("STEPS", "HEART_RATE", "EXERCISE", "DISTANCE").forEach { grant("READ_$it", "WRITE_$it") }
        val granted = bridge.permissions().filter { it.granted }.map { it.native_type }.toSet()
        assertEquals(setOf("StepsRecord", "HeartRateRecord", "ExerciseSessionRecord.running"), granted) // partial grant
        val phone = assertIs<NativePhoneResult.Available>(NativePhoneSource.resolve(context)).source
        val me = HandoffScope("synthetic", "synthetic", "synthetic")
        val stranger = assertNotNull(HealthConnectBridge.create(context, OriginPolicy(listOf("com.unknown.app"))))
        val phoneOnly = assertNotNull(HealthConnectBridge.create(context, OriginPolicy(emptyList(), phone)))
        val tracking = bridge.startTracking(me)
        val strangerTracking = stranger.startTracking(me)
        val phoneTracking = phoneOnly.startTracking(me)
        assertEquals(setOf(BridgeType.STEPS, BridgeType.HEART_RATE, BridgeType.RUNNING), tracking.types)

        val client = HealthConnectClient.getOrCreate(context)
        val meta = Metadata.manualEntry()
        val end = start.plusSeconds(1800)
        val ids = client.insertRecords(
            listOf<Record>(
                StepsRecord(start, offset, end, offset, 4200, meta),
                HeartRateRecord(
                    start, offset, end, offset,
                    listOf(HeartRateRecord.Sample(start, 61), HeartRateRecord.Sample(start.plusSeconds(60), 63)), meta,
                ),
                ExerciseSessionRecord(start, offset, end, offset, meta, ExerciseSessionRecord.EXERCISE_TYPE_RUNNING),
                DistanceRecord(start, offset, end, offset, Length.meters(5000.0), meta),
            ),
        ).recordIdsList
        try {
            val steps = bridge.readPage(BridgeType.STEPS, start, Instant.now()).records.single()
            assertEquals(4200.0, steps.value)
            assertEquals(self, steps.source_origin)
            assertTrue(steps.start.endsWith("+02:00"))
            val heart = bridge.readPage(BridgeType.HEART_RATE, start, Instant.now()).records
            assertEquals(listOf(61.0, 63.0), heart.map { it.value })
            val run = bridge.readPage(BridgeType.RUNNING, start, Instant.now()).records.single()
            assertEquals(5000.0, assertNotNull(run.value), 0.5)
            assertTrue(bridge.readPage(BridgeType.OXYGEN_SATURATION, start, Instant.now()).records.isEmpty()) // not granted

            assertTrue(stranger.readPage(BridgeType.STEPS, start, Instant.now()).records.isEmpty())
            // Records this test wrote are not the phone's own, so choosing the phone must not return them.
            assertTrue(phoneOnly.readPage(BridgeType.STEPS, start, Instant.now()).records.none { it.source_record_id == ids[0] })

            val stepsAdded = bridge.changes(me, tracking, BridgeType.STEPS)
            val heartAdded = bridge.changes(me, tracking, BridgeType.HEART_RATE)
            assertEquals(listOf(ids[0]), stepsAdded.page.records.map { it.source_record_id })
            assertEquals(2, heartAdded.page.records.size)
            assertEquals(1, bridge.changes(me, tracking, BridgeType.RUNNING).page.records.size)
            val phoneAdded = phoneOnly.changes(me, phoneTracking, BridgeType.STEPS)
            assertTrue(phoneAdded.page.records.isEmpty() && phoneAdded.page.excludedByOrigin == 1)
            // The service itself applies the app filter, so an unlisted app's data is not even returned.
            assertEquals(BridgePage(), stranger.changes(me, strangerTracking, BridgeType.STEPS).page)

            client.deleteRecords(StepsRecord::class, listOf(ids[0]), emptyList())
            client.deleteRecords(HeartRateRecord::class, listOf(ids[1]), emptyList())
            assertEquals(listOf(ids[0]), bridge.changes(me, stepsAdded.tracking, BridgeType.STEPS).page.deletedRecordIds)
            assertEquals(listOf(ids[1]), bridge.changes(me, heartAdded.tracking, BridgeType.HEART_RATE).page.deletedRecordIds)
            for ((other, state) in listOf(stranger to strangerTracking, phoneOnly to phoneAdded.tracking)) {
                assertTrue(other.changes(me, state, BridgeType.STEPS).page.deletedRecordIds.isEmpty())
            }

            // Deleted and written again under the same ID between two reads: the record still exists.
            fun again(count: Long) = listOf(
                StepsRecord(start, offset, end, offset, count, Metadata.manualEntry(clientRecordId = "synthetic-again")),
            )
            var position = bridge.startTracking(me, listOf(BridgeType.STEPS))
            val sameId = client.insertRecords(again(10)).recordIdsList.single()
            position = bridge.changes(me, position, BridgeType.STEPS).tracking
            client.deleteRecords(StepsRecord::class, listOf(sameId), emptyList())
            assertEquals(sameId, client.insertRecords(again(20)).recordIdsList.single())
            val rewritten = bridge.changes(me, position, BridgeType.STEPS)
            assertEquals(listOf(20.0), rewritten.page.records.map { it.value })
            assertTrue(rewritten.page.deletedRecordIds.isEmpty())
            client.deleteRecords(StepsRecord::class, listOf(sameId), emptyList())
            val gone = bridge.changes(me, rewritten.tracking, BridgeType.STEPS)
            assertEquals(listOf(sameId), gone.page.deletedRecordIds)
            // Written and deleted between two reads: never delivered, so nothing to report.
            client.deleteRecords(StepsRecord::class, client.insertRecords(again(30)).recordIdsList, emptyList())
            assertEquals(BridgePage(), bridge.changes(me, gone.tracking, BridgeType.STEPS).page)

            // Health Connect answers an unusable token the same way as an expired one.
            val broken = assertNotNull(ChangeTracking.decode(tracking.encode().replace(Regex("\"token\":\"[^\"]*\""), "\"token\":\"0\"")))
            val expired = bridge.changes(me, broken, BridgeType.STEPS)
            assertEquals(ReadStatus.TRACKING_EXPIRED, expired.page.status)
            assertTrue(expired.page.resyncRequired && BridgeType.STEPS !in expired.tracking.types)
        } finally {
            client.deleteRecords(StepsRecord::class, listOf(ids[0]), emptyList())
            client.deleteRecords(HeartRateRecord::class, listOf(ids[1]), emptyList())
            client.deleteRecords(ExerciseSessionRecord::class, listOf(ids[2]), emptyList())
            client.deleteRecords(DistanceRecord::class, listOf(ids[3]), emptyList())
        }
    }
}
