package com.koras.healthconnect.bridge

import com.koras.healthconnect.bridge.OriginPolicy.Decision
import kotlin.test.Test
import kotlin.test.assertEquals

class OriginPolicyTest {
    @Test
    fun heldOriginsAreRefusedEvenWhenAllowlisted() {
        val held = listOf("com.strava", "COM.Strava.stravaride", "com.ouraring.oura", "com.\uFF53trava", "x-oura_v2", "com.mystrava", "com.s.trava")
        val policy = OriginPolicy(held + "com.example.tracker")
        held.forEach { assertEquals(Decision.POLICY_HOLD, policy.decide(it), it) }
        assertEquals(setOf("com.example.tracker"), policy.allowed)
    }

    @Test
    fun unknownAndMissingOriginsFailClosed() {
        val policy = OriginPolicy(listOf("com.example.tracker"))
        assertEquals(Decision.ALLOWED, policy.decide("com.example.tracker"))
        assertEquals(Decision.NOT_ALLOWED, policy.decide("com.Example.tracker")) // package names are case-sensitive
        assertEquals(emptySet(), OriginPolicy(listOf("com.\u0455trava", "com.str\u200Bava", "")).allowed)
        assertEquals(Decision.NOT_ALLOWED, policy.decide("com.example.tracker.other"))
        assertEquals(Decision.MISSING, policy.decide(null))
        assertEquals(Decision.MISSING, policy.decide("  "))
        assertEquals(Decision.NOT_ALLOWED, OriginPolicy(emptyList()).decide("com.example.tracker"))
    }
}
