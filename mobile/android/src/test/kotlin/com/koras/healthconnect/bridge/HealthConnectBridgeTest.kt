package com.koras.healthconnect.bridge

import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.HealthConnectFeatures
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.ActiveCaloriesBurnedRecord
import androidx.health.connect.client.records.DistanceRecord
import androidx.health.connect.client.records.ExerciseSessionRecord
import androidx.health.connect.client.records.HeartRateRecord
import androidx.health.connect.client.records.HeartRateVariabilityRmssdRecord
import androidx.health.connect.client.records.OxygenSaturationRecord
import androidx.health.connect.client.records.Record
import androidx.health.connect.client.records.RestingHeartRateRecord
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.records.Vo2MaxRecord
import androidx.health.connect.client.records.metadata.Metadata
import androidx.health.connect.client.testing.FakeHealthConnectClient
import androidx.health.connect.client.testing.FakePermissionController
import androidx.health.connect.client.testing.stubs.stub
import androidx.health.connect.client.units.Energy
import androidx.health.connect.client.units.Length
import androidx.health.connect.client.units.Percentage
import com.koras.healthconnect.bridge.samsung.SamsungHealthBridge
import com.koras.healthconnect.bridge.samsung.SamsungHealthReader
import com.koras.healthconnect.bridge.samsung.SamsungReading
import com.koras.healthconnect.bridge.samsung.SamsungReadings
import com.koras.healthconnect.bridge.samsung.SamsungType
import java.io.File
import java.time.Clock
import java.time.Instant
import java.time.ZoneOffset
import kotlin.coroutines.cancellation.CancellationException
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue
import kotlinx.coroutines.test.runTest
import org.junit.Assume.assumeTrue

/** Uses Google's in-memory fake client and synthetic records only. */
class HealthConnectBridgeTest {
    private val origin = "com.example.synthetic.tracker"
    private val start = Instant.parse("2026-05-31T06:00:00Z")
    private val end = start.plusSeconds(3600)
    private val until = end.plusSeconds(60) // the fake drops records that end exactly at the window's end
    private val offset = ZoneOffset.ofHours(2)
    private val clock = Clock.fixed(Instant.parse("2026-06-01T12:00:00Z"), ZoneOffset.UTC)
    private val controller = FakePermissionController(grantAll = false)
    private val client = FakeHealthConnectClient(origin, clock, controller)
    private val service = UnfilteredChangesClient(client)
    private val bridge = HealthConnectBridge(service, OriginPolicy(listOf(origin)), clock)
    private val meta = Metadata.manualEntry()

    private fun grant(vararg types: BridgeType) =
        controller.replaceGrantedPermissions(HealthConnectBridge.permissionsToRequest(types.toList()))

    private fun steps(count: Long, at: Instant = start) =
        StepsRecord(at, offset, at.plusSeconds(3600), offset, count, meta)

    private fun samples(): List<Record> = listOf(
        HeartRateRecord(start, offset, end, offset, listOf(HeartRateRecord.Sample(start, 62)), meta),
        RestingHeartRateRecord(start, offset, 51, meta),
        steps(8200),
        OxygenSaturationRecord(start, offset, Percentage(97.0), meta),
        HeartRateVariabilityRmssdRecord(start, offset, 48.5, meta),
        Vo2MaxRecord(start, offset, meta, 47.5, Vo2MaxRecord.MEASUREMENT_METHOD_OTHER),
        ActiveCaloriesBurnedRecord(start, offset, end, offset, Energy.kilojoules(878.64), meta),
        ExerciseSessionRecord(
            start, offset, start.plusSeconds(1800), offset, meta, ExerciseSessionRecord.EXERCISE_TYPE_RUNNING,
        ),
        distance(0, 10, 1700.0),
        distance(10, 30, 3300.0),
    )

    private fun distance(fromMinute: Long, toMinute: Long, meters: Double) = DistanceRecord(
        start.plusSeconds(fromMinute * 60), offset, start.plusSeconds(toMinute * 60), offset, Length.meters(meters), meta,
    )

    private suspend fun readAll(): List<NativeRecord> =
        BridgeType.entries.flatMap { bridge.readPage(it, start, until).records }

    @Test
    fun everyTypeIsMappedToContractUnitsWithItsOffset() = runTest {
        grant(*BridgeType.entries.toTypedArray())
        client.insertRecords(samples())
        val records = readAll().associateBy { it.native_type }
        val expected = mapOf(
            "HeartRateRecord" to (62.0 to "bpm"), "RestingHeartRateRecord" to (51.0 to "bpm"),
            "StepsRecord" to (8200.0 to "count"), "OxygenSaturationRecord" to (97.0 to "%"),
            "HeartRateVariabilityRmssdRecord" to (48.5 to "hrv_ms"), "Vo2MaxRecord" to (47.5 to "mL/kg/min"),
            "ActiveCaloriesBurnedRecord" to (210.0 to "kcal"), "ExerciseSessionRecord.running" to (5000.0 to "m"),
        )
        assertEquals(expected.keys, records.keys)
        for ((type, pair) in expected) {
            val record = records.getValue(type)
            assertEquals(pair.first, assertNotNull(record.value), 0.01, type)
            assertEquals(pair.second, record.unit)
            assertEquals("2026-05-31T08:00:00+02:00", record.start)
            assertEquals(origin, record.source_origin)
        }
        assertEquals(1800.0, records.getValue("ExerciseSessionRecord.running").duration_seconds)
        assertTrue(records.getValue("HeartRateRecord").source_record_id.endsWith("/0"))
    }

    @Test
    fun deniedPartialAndRevokedPermissionsExportNothing() = runTest {
        client.insertRecords(samples())
        grant()
        assertTrue(bridge.permissions().none { it.granted } && readAll().isEmpty())
        assertTrue(bridge.startTracking(HandoffScope("t", "s", "g")).types.isEmpty())
        grant(BridgeType.STEPS)
        assertEquals(listOf("StepsRecord"), readAll().map { it.native_type })
        controller.revokePermission(HealthConnectBridge.readPermission(BridgeType.STEPS))
        assertTrue(readAll().isEmpty())
    }

    @Test
    fun runningWithoutDistancePermissionHasNoDistance() = runTest {
        controller.replaceGrantedPermissions(setOf(HealthConnectBridge.readPermission(BridgeType.RUNNING)))
        client.insertRecords(samples())
        val run = bridge.readPage(BridgeType.RUNNING, start, until).records.single()
        assertNull(run.value)
        assertNull(run.unit)
    }

    @Test
    fun overlappingOrForeignDistanceIsNotGuessed() = runTest {
        grant(BridgeType.RUNNING)
        client.setPackageName("com.unknown.app")
        client.insertRecords(listOf(distance(0, 30, 9999.0)))
        client.setPackageName(origin)
        client.insertRecords(samples())
        assertEquals(5000.0, bridge.readPage(BridgeType.RUNNING, start, until).records.single().value)
        client.insertRecords(listOf(distance(5, 15, 800.0)))
        assertNull(bridge.readPage(BridgeType.RUNNING, start, until).records.single().value)
    }

    @Test
    fun distanceCrossingTheSessionIsNotGuessed() = runTest {
        grant(BridgeType.RUNNING)
        client.insertRecords(samples().filter { it is ExerciseSessionRecord })
        client.insertRecords(listOf(distance(1, 29, 4000.0)))
        assertEquals(4000.0, bridge.readPage(BridgeType.RUNNING, start, until).records.single().value)
        client.insertRecords(listOf(distance(29, 31, 200.0)))
        assertNull(bridge.readPage(BridgeType.RUNNING, start, until).records.single().value)
    }

    @Test
    fun platformFailuresCarryAReasonOnly() = runTest {
        grant(BridgeType.STEPS)
        val expected = mapOf(
            SecurityException("the user") to HealthConnectBridgeException.Reason.BACKGROUND_NOT_ALLOWED, // steps are granted
            java.io.IOException("the user") to HealthConnectBridgeException.Reason.SERVICE_UNAVAILABLE,
            IllegalArgumentException("the user") to HealthConnectBridgeException.Reason.INVALID_REQUEST,
            IllegalStateException("the user") to HealthConnectBridgeException.Reason.SERVICE_FAILED,
        )
        for ((thrown, reason) in expected) {
            client.overrides.readRecords = stub { throw thrown }
            val error = assertFailsWith<HealthConnectBridgeException> { bridge.readPage(BridgeType.STEPS, start, until) }
            assertEquals(reason, error.reason)
            assertNull(error.cause)
            assertTrue("user" !in error.message.orEmpty())
        }
        client.overrides.readRecords = stub { throw SecurityException("the user") }
        controller.grantPermission(HealthPermission.PERMISSION_READ_HEALTH_DATA_IN_BACKGROUND) // so that is not the cause
        val denied = assertFailsWith<HealthConnectBridgeException> { bridge.readPage(BridgeType.STEPS, start, until) }
        assertEquals(HealthConnectBridgeException.Reason.PERMISSION_DENIED, denied.reason)
        client.overrides.readRecords = stub { throw CancellationException("stopped") }
        assertFailsWith<CancellationException> { bridge.readPage(BridgeType.STEPS, start, until) }
    }

    @Test
    fun revocationBetweenPagesIsNotMistakenForTheEnd() = runTest {
        grant(BridgeType.STEPS)
        client.insertRecords(List(3) { steps(it + 1L, start.plusSeconds(3600L * it)) })
        val token = assertNotNull(bridge.readPage(BridgeType.STEPS, start, start.plusSeconds(86_400), 2).nextPageToken)
        grant()
        val error = assertFailsWith<HealthConnectBridgeException> {
            bridge.readPage(BridgeType.STEPS, start, start.plusSeconds(86_400), 2, token)
        }
        assertEquals(HealthConnectBridgeException.Reason.PERMISSION_DENIED, error.reason)
    }

    @Test
    fun heldAndUnlistedOriginsNeverLeaveTheDevice() = runTest {
        grant(BridgeType.STEPS)
        val connection = HandoffScope("t", "s", "g")
        val tracking = bridge.startTracking(connection)
        for (app in listOf("com.strava", "com.ouraring.oura", "com.unknown.app", origin)) {
            client.setPackageName(app)
            client.insertRecords(listOf(steps(100)))
        }
        assertEquals(listOf(origin), bridge.readPage(BridgeType.STEPS, start, until).records.map { it.source_origin })
        val changes = bridge.changes(connection, tracking, BridgeType.STEPS).page
        assertEquals(listOf(origin), changes.records.map { it.source_origin })
        assertEquals(3, changes.excludedByOrigin)
        // Health Connect treats an empty filter as "all apps"; an empty allowlist must still mean "none".
        val closed = HealthConnectBridge(client, OriginPolicy(listOf("com.strava")), clock)
        assertEquals(BridgePage(status = ReadStatus.NO_SOURCE_ALLOWED), closed.readPage(BridgeType.STEPS, start, until))
    }

    @Test
    fun pagesAreFollowedWithoutLossOrDuplicates() = runTest {
        grant(BridgeType.STEPS)
        client.insertRecords(List(5) { steps(it + 1L, start.plusSeconds(3600L * it)) })
        val seen = mutableListOf<NativeRecord>()
        var token: String? = null
        do {
            val page = bridge.readPage(BridgeType.STEPS, start, start.plusSeconds(86_400), 2, token)
            seen += page.records
            token = page.nextPageToken
        } while (token != null)
        assertEquals(listOf(1.0, 2.0, 3.0, 4.0, 5.0), seen.map { it.value })
        assertEquals(5, seen.map { it.source_record_id }.toSet().size)
    }

    @Test
    fun historyLimitIsReportedNotAssumed() = runTest {
        grant(BridgeType.STEPS)
        val old = clock.instant().minusSeconds(40 * 86_400L)
        assertTrue(bridge.readPage(BridgeType.STEPS, old, until).historyMayBeTruncated)
        assertTrue(!bridge.readPage(BridgeType.STEPS, start, until).historyMayBeTruncated)
        controller.grantPermission(HealthPermission.PERMISSION_READ_HEALTH_DATA_HISTORY)
        assertTrue(!bridge.readPage(BridgeType.STEPS, old, until).historyMayBeTruncated)
    }

    @Test
    fun historyAndBackgroundScopesAreChecked() = runTest {
        assertEquals(ReadScopes(ScopeState.UNSUPPORTED, ScopeState.UNSUPPORTED), bridge.scopes())
        service.features = object : HealthConnectFeatures {
            override fun getFeatureStatus(feature: Int) = HealthConnectFeatures.FEATURE_STATUS_AVAILABLE
        }
        grant(BridgeType.STEPS)
        assertEquals(ReadScopes(ScopeState.NOT_GRANTED, ScopeState.NOT_GRANTED), bridge.scopes())
        controller.grantPermission(HealthPermission.PERMISSION_READ_HEALTH_DATA_IN_BACKGROUND)
        assertEquals(ReadScopes(ScopeState.NOT_GRANTED, ScopeState.GRANTED), bridge.scopes())
        controller.grantPermission(HealthPermission.PERMISSION_READ_HEALTH_DATA_HISTORY)
        assertEquals(ReadScopes(ScopeState.GRANTED, ScopeState.GRANTED), bridge.scopes())
    }

    @Test
    fun onlyAnInstalledAndCurrentServiceIsAvailable() {
        val expected = mapOf(
            HealthConnectClient.SDK_AVAILABLE to Availability.AVAILABLE,
            HealthConnectClient.SDK_UNAVAILABLE_PROVIDER_UPDATE_REQUIRED to Availability.UPDATE_REQUIRED,
            HealthConnectClient.SDK_UNAVAILABLE to Availability.UNAVAILABLE,
            -1 to Availability.UNAVAILABLE,
        )
        expected.forEach { (status, availability) -> assertEquals(availability, HealthConnectBridge.availability(status)) }
    }

    @Test
    fun readsAreBoundedAndPermissionsAreMinimal() = runTest {
        assertFailsWith<IllegalArgumentException> { bridge.readPage(BridgeType.STEPS, end, start) }
        assertFailsWith<IllegalArgumentException> { bridge.readPage(BridgeType.STEPS, start, until, pageSize = 1001) }
        val all = HealthConnectBridge.permissionsToRequest(BridgeType.entries)
        assertEquals(9, all.size) // eight types plus distance
        assertTrue(all.all { ".READ_" in it && "HISTORY" !in it && "BACKGROUND" !in it })
        assertEquals(1, HealthConnectBridge.permissionsToRequest(listOf(BridgeType.STEPS)).size)
    }

    private fun samsung(originPackage: String? = origin, supported: Boolean = true, granted: Set<SamsungType> = SamsungType.entries.toSet()) =
        SamsungHealthBridge(
            object : SamsungHealthReader {
                override fun deviceSupported() = supported
                override suspend fun grantedTypes() = granted
                override suspend fun read(type: SamsungType, start: Instant, end: Instant, limit: Int, pageToken: String?) =
                    SamsungReadings(listOf(
                    when (type) {
                        SamsungType.HEART_RATE -> SamsungReading(type, "h1", start, null, offset, 62.0, originPackage)
                        SamsungType.STEPS -> SamsungReading(type, "s1", start, end, offset, 8200.0, originPackage)
                        SamsungType.RUNNING ->
                            SamsungReading(type, "e1", start, start.plusSeconds(1800), offset, 5000.0, originPackage)
                    },
                    ), nextPageToken = if (pageToken == null) "more" else null)
            },
            OriginPolicy(listOf(origin)),
        )

    /** Rules around the vendor SDK only. This does not show that Samsung's SDK itself works. */
    @Test
    fun samsungRulesFailClosedAroundAFakeReader() = runTest {
        assertEquals(5000.0, samsung().readPage(SamsungType.RUNNING, start, until).records.single().value)
        assertEquals("more", samsung().readPage(SamsungType.STEPS, start, until).nextPageToken) // never cut off silently
        assertNull(samsung().readPage(SamsungType.STEPS, start, until, pageToken = "more").nextPageToken)
        for (closed in listOf(samsung(supported = false), samsung(granted = emptySet()))) {
            val page = closed.readPage(SamsungType.STEPS, start, until)
            assertTrue(page.records.isEmpty() && page.status != ReadStatus.READ && closed.permissions().none { it.granted })
        }
        for (app in listOf(null, "com.strava", "com.unknown.app")) {
            val page = samsung(app).readPage(SamsungType.STEPS, start, until)
            assertTrue(page.records.isEmpty() && page.excludedByOrigin == 1)
        }
        assertFailsWith<IllegalArgumentException> { samsung().readPage(SamsungType.STEPS, end, start) }
    }

    /** Writes signed envelopes for the Python receiver to verify (see tooling/native_checks.py). */
    @Test
    fun writeInteropEnvelopes() = runTest {
        val out = System.getenv("KORAS_HANDOFF_OUT")
        val key = System.getenv("KORAS_HANDOFF_KEY")
        assumeTrue("interop output not requested", out != null && key != null)
        grant(*BridgeType.entries.toTypedArray())
        client.insertRecords(samples())
        val vendor = samsung()
        val samsungPage = BridgePage(SamsungType.entries.flatMap { vendor.readPage(it, start, until).records })
        write(out!!, key!!, HealthConnectBridge.PLATFORM, bridge.permissions(), BridgePage(readAll()))
        write(out, key, SamsungHealthBridge.PLATFORM, vendor.permissions(), samsungPage)
    }

    private fun write(out: String, key: String, platform: String, permissions: List<PermissionGrant>, page: BridgePage) {
        val scope = HandoffScope("tenant-a", "subject-1", "native-grant")
        val envelope = HandoffSigner.envelopes(platform, scope, permissions, page, clock.instant()).single()
        val sealed = HandoffSigner.seal(envelope, key.chunked(2).map { it.toInt(16).toByte() }.toByteArray())
        File(out, "$platform.json").writeBytes(sealed.payload)
        File(out, "$platform.sig").writeText(sealed.signature)
    }
}
