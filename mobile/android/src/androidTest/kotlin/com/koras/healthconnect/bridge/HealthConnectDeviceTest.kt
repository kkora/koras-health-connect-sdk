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
        val token = assertNotNull(bridge.changesToken())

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

            val stranger = assertNotNull(HealthConnectBridge.create(context, OriginPolicy(listOf("com.unknown.app"))))
            assertTrue(stranger.readPage(BridgeType.STEPS, start, Instant.now()).records.isEmpty())
            // Records this test wrote are not the phone's own, so choosing the phone must not return them.
            val phoneOnly = assertNotNull(HealthConnectBridge.create(context, OriginPolicy(emptyList(), phone)))
            assertTrue(phoneOnly.readPage(BridgeType.STEPS, start, Instant.now()).records.none { it.source_record_id == ids[0] })
            assertEquals(3, phoneOnly.changes(token).page.excludedByOrigin)
            assertEquals(3, stranger.changes(token).page.excludedByOrigin)

            val changes = bridge.changes(token)
            assertEquals(4, changes.page.records.size) // steps, two heart-rate samples, one run
            client.deleteRecords(StepsRecord::class, listOf(ids[0]), emptyList())
            assertEquals(listOf(ids[0]), bridge.changes(assertNotNull(changes.nextToken)).page.deletedRecordIds)
        } finally {
            client.deleteRecords(StepsRecord::class, listOf(ids[0]), emptyList())
            client.deleteRecords(HeartRateRecord::class, listOf(ids[1]), emptyList())
            client.deleteRecords(ExerciseSessionRecord::class, listOf(ids[2]), emptyList())
            client.deleteRecords(DistanceRecord::class, listOf(ids[3]), emptyList())
        }
    }
}
