package com.koras.healthconnect.bridge

import android.health.connect.HealthConnectException
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.records.metadata.Metadata
import androidx.health.connect.client.testing.FakeHealthConnectClient
import androidx.health.connect.client.testing.FakePermissionController
import java.time.Clock
import java.time.Instant
import java.time.ZoneOffset
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertIs
import kotlin.test.assertTrue
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.test.runTest

/** Synthetic records in Google's fake client. The phone identifier below is made up. */
class NativePhoneSourceTest {
    private val phoneId = "com.android.healthconnect.phone.synthetic0000"
    private val tracker = "com.example.synthetic.tracker"
    private val start = Instant.parse("2026-05-31T06:00:00Z")
    private val until = start.plusSeconds(3660)
    private val clock = Clock.fixed(Instant.parse("2026-06-01T12:00:00Z"), ZoneOffset.UTC)
    private val controller = FakePermissionController(grantAll = false)
    private val client = FakeHealthConnectClient(tracker, clock, controller)
    private val phone = NativePhoneSource(phoneId, setOf(BridgeType.STEPS))

    private fun bridge(vararg apps: String, native: NativePhoneSource? = null) =
        HealthConnectBridge(client, OriginPolicy(apps.toList(), native), clock)

    private suspend fun HealthConnectBridge.steps() = readPage(BridgeType.STEPS, start, until)

    private fun grant(vararg types: BridgeType) =
        controller.replaceGrantedPermissions(HealthConnectBridge.permissionsToRequest(types.toList()))

    private suspend fun insertStepsFrom(vararg apps: String) = apps.forEachIndexed { index, app ->
        client.setPackageName(app)
        val record = StepsRecord(start, null, start.plusSeconds(3600), null, index + 1L, Metadata.manualEntry())
        client.insertRecords(listOf(record))
    }

    @Test
    fun phoneRecordsAreReadOnlyWhenChosenAndNothingElseComesAlong() = runTest {
        grant(BridgeType.STEPS)
        val chosen = bridge(native = phone)
        val connection = HandoffScope("t", "s", "g")
        val tracking = chosen.startTracking(connection)
        insertStepsFrom(phoneId, tracker, "com.strava", "com.ouraring.oura", "com.garmin.android.apps.connectmobile", "android")
        assertEquals(listOf(1.0), chosen.steps().records.map { it.value })
        val changes = chosen.changes(connection, tracking, BridgeType.STEPS).page
        assertEquals(listOf(1.0), changes.records.map { it.value })
        assertEquals(NativePhoneSource.HANDOFF_ORIGIN, changes.records.single().source_origin)
        assertEquals(5, changes.excludedByOrigin)
        assertEquals(ReadStatus.NO_SOURCE_ALLOWED, bridge().steps().status) // not chosen: still default-deny
        assertEquals(listOf(2.0), bridge(tracker).steps().records.map { it.value })
        assertEquals(setOf(1.0, 2.0), bridge(tracker, native = phone).steps().records.map { it.value }.toSet())
        val other = NativePhoneSource("com.android.healthconnect.phone.other", setOf(BridgeType.STEPS))
        assertTrue(bridge(native = other).steps().records.isEmpty()) // exact match, not the common prefix
    }

    @Test
    fun theIdentifierOfThePhoneNeverLeavesIt() = runTest {
        grant(BridgeType.STEPS)
        insertStepsFrom(phoneId)
        for (bridge in listOf(bridge(native = phone), bridge(phoneId))) { // chosen, or typed in by hand
            val page = bridge.steps()
            assertEquals(NativePhoneSource.HANDOFF_ORIGIN, page.records.single().source_origin)
            assertTrue("synthetic0000" !in page.toString())
        }
        val renamed = NativePhoneSource("vendor.phone.unique123", setOf(BridgeType.STEPS)) // the prefix is not guaranteed
        insertStepsFrom("vendor.phone.unique123")
        assertEquals(NativePhoneSource.HANDOFF_ORIGIN, bridge(native = renamed).steps().records.single().source_origin)
        assertTrue("synthetic0000" !in phone.toString())
    }

    @Test
    fun emptyResultsSayWhyTheyAreEmpty() = runTest {
        assertEquals(ReadStatus.PERMISSION_DENIED, bridge(native = phone).steps().status)
        assertEquals(ReadStatus.PERMISSION_DENIED, bridge().steps().status)
        grant(BridgeType.STEPS, BridgeType.HEART_RATE)
        assertEquals(ReadStatus.NO_SOURCE_ALLOWED, bridge().steps().status)
        assertEquals(BridgePage(), bridge(native = phone).steps()) // a genuine zero
        suspend fun heart(bridge: HealthConnectBridge) = bridge.readPage(BridgeType.HEART_RATE, start, until).status
        assertEquals(ReadStatus.NOT_PROVIDED_BY_PHONE, heart(bridge(native = phone)))
        assertEquals(ReadStatus.READ, heart(bridge(tracker, native = phone))) // another source could have had it
        // The phone's list only explains an empty result. It never hides records.
        insertStepsFrom(phoneId)
        assertEquals(1, bridge(native = NativePhoneSource(phoneId, emptySet())).steps().records.size)
    }

    @Test
    fun revokedAccessStopsAndNewAccessResumes() = runTest {
        grant(BridgeType.STEPS)
        insertStepsFrom(phoneId)
        val bridge = bridge(native = phone)
        assertEquals(1, bridge.steps().records.size)
        controller.revokeAllPermissions()
        assertEquals(BridgePage(status = ReadStatus.PERMISSION_DENIED), bridge.steps())
        grant(BridgeType.STEPS)
        assertEquals(1, bridge.steps().records.size)
    }

    @Test
    fun lookupResultsAndFailuresAreToldApart() = runTest {
        val names = setOf("StepsRecord", "ExerciseSessionRecord", "SomethingNew")
        val found = assertIs<NativePhoneResult.Available>(NativePhoneSource.resolve { NativePhoneSource.Lookup(phoneId, names) })
        assertEquals(setOf(BridgeType.STEPS, BridgeType.RUNNING), found.source.types)
        val failures = mapOf(
            HealthConnectException.ERROR_SECURITY to NativePhoneResult.PermissionRequired,
            HealthConnectException.ERROR_UNSUPPORTED_OPERATION to NativePhoneResult.Unsupported,
            HealthConnectException.ERROR_INTERNAL to NativePhoneResult.Failed,
        )
        for ((code, expected) in failures) {
            assertEquals(expected, NativePhoneSource.resolve { throw NativePhoneSource.LookupException(code) })
        }
        assertEquals(NativePhoneResult.PermissionRequired, NativePhoneSource.resolve { throw SecurityException("details") })
        assertEquals(NativePhoneResult.Unsupported, NativePhoneSource.resolve { throw NoSuchMethodError("details") })
        assertEquals(NativePhoneResult.Failed, NativePhoneSource.resolve { throw IllegalStateException("details") })
        assertEquals(NativePhoneResult.Failed, NativePhoneSource.resolve { awaitCancellation() }) // no answer
        assertFailsWith<CancellationException> { NativePhoneSource.resolve { throw CancellationException("stopped") } }
        for (bad in listOf("", "com.strava", "com.ouraring.oura", "not an id")) {
            assertEquals(NativePhoneResult.Failed, NativePhoneSource.resolve { NativePhoneSource.Lookup(bad, names) }, bad)
        }
        assertTrue(OriginPolicy(emptyList(), NativePhoneSource("com.strava", BridgeType.entries.toSet())).allowed.isEmpty())
    }
}
