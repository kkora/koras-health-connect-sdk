package com.koras.healthconnect.bridge

import kotlin.test.Test
import kotlin.test.assertEquals

/** Not executed in this repository (no Kotlin toolchain). */
class HandoffSignerTest {
    @Test
    fun signatureIsHex64() {
        val sig = HandoffSigner.sign("{}".toByteArray(), ByteArray(32) { 0x6b })
        assertEquals(64, sig.length)
    }
}
