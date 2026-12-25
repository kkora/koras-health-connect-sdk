package com.koras.healthconnect.bridge

import java.text.Normalizer
import java.util.Locale

/**
 * Decides on the device which writing apps' records may leave it (ADR-015). The receiver enforces the same rule
 * again; filtering here keeps refused health data on the device. Package names must match exactly.
 */
class OriginPolicy(allowedOrigins: Collection<String>) {
    enum class Decision { ALLOWED, POLICY_HOLD, NOT_ALLOWED, MISSING }

    /** The usable allowlist: policy-held and malformed origins are dropped even if a caller lists them. */
    val allowed: Set<String> = allowedOrigins.map(String::trim).filter { VALID.matches(it) && !isHeld(it) }.toSet()

    fun decide(origin: String?): Decision = when {
        origin == null || fold(origin).isEmpty() -> Decision.MISSING
        isHeld(origin) -> Decision.POLICY_HOLD
        origin in allowed -> Decision.ALLOWED
        else -> Decision.NOT_ALLOWED
    }

    companion object {
        /** Provider families on policy hold (HC-SDK-002, HC-SDK-007). */
        private val HELD_FAMILIES = listOf("strava", "oura")
        private val SEPARATORS = Regex("[^a-z0-9]+")
        private val VALID = Regex("[A-Za-z0-9][A-Za-z0-9._-]*")

        internal fun isHeld(origin: String): Boolean {
            val parts = fold(origin).split(SEPARATORS).filter { it.isNotEmpty() }
            val joined = parts.joinToString("")
            return "strava" in joined || (parts + joined).any { part -> HELD_FAMILIES.any(part::startsWith) }
        }

        private fun fold(value: String): String =
            Normalizer.normalize(value, Normalizer.Form.NFKC).lowercase(Locale.ROOT).trim()
    }
}
