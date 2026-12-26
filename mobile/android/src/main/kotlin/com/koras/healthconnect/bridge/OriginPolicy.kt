package com.koras.healthconnect.bridge

import java.text.Normalizer
import java.util.Locale

/**
 * Decides on the device which writing apps' records may leave it (ADR-015). The receiver enforces the same rule
 * again; filtering here keeps refused health data on the device. Package names must match exactly.
 *
 * The phone's own records are a separate choice: they are allowed only if [nativePhone] is given.
 */
class OriginPolicy(allowedOrigins: Collection<String>, internal val nativePhone: NativePhoneSource? = null) {
    enum class Decision { ALLOWED, POLICY_HOLD, NOT_ALLOWED, MISSING }

    /** The usable allowlist: policy-held and malformed origins are dropped even if a caller lists them. */
    val allowed: Set<String> =
        (allowedOrigins.map(String::trim) + listOfNotNull(nativePhone?.packageName)).filter(::isUsable).toSet()

    fun decide(origin: String?): Decision = when {
        origin == null || fold(origin).isEmpty() -> Decision.MISSING
        isHeld(origin) -> Decision.POLICY_HOLD
        origin in allowed -> Decision.ALLOWED
        else -> Decision.NOT_ALLOWED
    }

    /** The origin to put in an envelope: the phone's identifier is unique to it, so a fixed label replaces it. */
    internal fun handoffOrigin(origin: String): String {
        val isPhone = origin == nativePhone?.packageName || origin.startsWith(NativePhoneSource.HANDOFF_ORIGIN + ".")
        return if (isPhone) NativePhoneSource.HANDOFF_ORIGIN else origin
    }

    companion object {
        /** Provider families on policy hold (HC-SDK-002, HC-SDK-007). */
        private val HELD_FAMILIES = listOf("strava", "oura")
        private val SEPARATORS = Regex("[^a-z0-9]+")
        private val VALID = Regex("[A-Za-z0-9][A-Za-z0-9._-]*")

        internal fun isUsable(origin: String): Boolean = VALID.matches(origin) && !isHeld(origin)

        internal fun isHeld(origin: String): Boolean {
            val parts = fold(origin).split(SEPARATORS).filter { it.isNotEmpty() }
            val joined = parts.joinToString("")
            return "strava" in joined || (parts + joined).any { part -> HELD_FAMILIES.any(part::startsWith) }
        }

        private fun fold(value: String): String =
            Normalizer.normalize(value, Normalizer.Form.NFKC).lowercase(Locale.ROOT).trim()
    }
}
