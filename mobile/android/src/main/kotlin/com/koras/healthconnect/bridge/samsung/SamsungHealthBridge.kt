package com.koras.healthconnect.bridge.samsung

import com.koras.healthconnect.bridge.NativeHandoffEnvelope

/**
 * Interface only. The Samsung Health Data SDK is not bundled: without partnership approval it works only in
 * developer mode, and its licence/redistribution terms are unverified. An approved app implements this
 * interface with the SDK it is licensed to ship.
 */
interface SamsungHealthBridge {
    fun deviceSupported(): Boolean

    suspend fun readPage(nativeType: String, startIso: String, endIso: String, limit: Int): NativeHandoffEnvelope
}
