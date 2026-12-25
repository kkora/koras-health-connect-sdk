package com.koras.healthconnect.bridge

import java.time.Instant
import java.time.ZoneOffset
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertNull
import kotlin.test.assertTrue
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

class HandoffSignerTest {
    private val key = ByteArray(32) { 0x6b }
    private val scope = HandoffScope("tenant-a", "subject-1", "native-grant")

    private fun record(id: Int, value: Double = 60.0) = NativeRecord(
        native_type = "HeartRateRecord", source_record_id = "r$id", start = "2026-05-31T08:00:00+02:00", value = value,
        unit = "bpm", source_origin = "com.example",
    )

    private fun envelopes(page: BridgePage, max: Int = NativeHandoffEnvelope.MAX_RECORDS) =
        HandoffSigner.envelopes(HealthConnectBridge.PLATFORM, scope, emptyList(), page, Instant.EPOCH, max)

    /** Same vector as the Swift and Python tests: HMAC-SHA256 of "{}" with 32 x "k". */
    @Test
    fun signatureMatchesPythonVector() {
        assertEquals("3ee8b232b00d38a65125697b8ca96902d432dd558eb14939ffda0723647e7f81", HandoffSigner.sign("{}".toByteArray(), key))
    }

    @Test
    fun shortKeysAreRefused() {
        assertFailsWith<IllegalArgumentException> { HandoffSigner.sign(ByteArray(0), ByteArray(31)) }
    }

    @Test
    fun defaultsAreEncodedAndNullsAreNot() {
        val sealed = HandoffSigner.seal(envelopes(BridgePage(listOf(record(1)))).single(), key)
        val body = Json.parseToJsonElement(sealed.payload.decodeToString()).jsonObject
        assertEquals("1.1", body.getValue("handoff_version").jsonPrimitive.content)
        assertTrue(body.getValue("envelope_id").jsonPrimitive.content.length >= 16)
        assertNull(body["next_page_token"])
        assertEquals(HandoffSigner.sign(sealed.payload, key), sealed.signature)
    }

    @Test
    fun nonFiniteValuesAndOversizedEnvelopesAreRefused() {
        for (bad in listOf(Double.NaN, Double.POSITIVE_INFINITY)) {
            val envelope = envelopes(BridgePage(listOf(record(1, bad)))).single()
            assertFailsWith<IllegalArgumentException> { HandoffSigner.seal(envelope, key) }
        }
        val many = envelopes(BridgePage(List(3) { record(it) })).single().copy(records = List(10_001) { record(it) })
        assertFailsWith<IllegalArgumentException> { HandoffSigner.seal(many, key) }
    }

    @Test
    fun largePagesAreSplitAndOnlyTheLastEnvelopeCarriesTheToken() {
        val page = BridgePage(List(5) { record(it) }, listOf("gone"), nextPageToken = "p2")
        val parts = envelopes(page, max = 2)
        assertEquals(listOf(2, 2, 1), parts.map { it.records.size })
        assertEquals(listOf(null, null, "p2"), parts.map { it.next_page_token })
        assertEquals(listOf(0, 0, 1), parts.map { it.deleted_record_ids.size })
        assertEquals(3, parts.map { it.envelope_id }.toSet().size)
    }

    @Test
    fun timestampsKeepTheSourceOffset() {
        val time = Instant.parse("2026-05-31T06:00:00Z")
        assertEquals("2026-05-31T08:00:00+02:00", time.toHandoffTimestamp(ZoneOffset.ofHours(2)))
        assertEquals("2026-05-31T06:00:00Z", time.toHandoffTimestamp(null))
    }
}
