package com.koras.healthconnect.bridge

import java.security.MessageDigest
import kotlinx.serialization.Serializable
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json

/**
 * Where change tracking stands for one connection: a change token per type, and the IDs of the records already handed
 * over. Health Connect reports a deletion as a bare ID, without the type or the app that wrote the record. The IDs are
 * therefore the only way to tell a deletion of a delivered record from one in another app's data.
 *
 * Objects never change; each step returns a new one. Keep the new one only after your backend accepted the page, so a
 * failed delivery is repeated. To reset tracking, drop the object and any stored copy.
 *
 * The tokens and record IDs belong to the user's device. Never send or log them, and leave a stored copy out of backups.
 */
class ChangeTracking private constructor(private val state: State) {
    @Serializable
    private data class State(val version: Int, val selection: String, val types: Map<String, TypeState>)

    @Serializable
    private data class TypeState(val token: String, val delivered: Set<String> = emptySet())

    /** Types being tracked. */
    val types: Set<BridgeType> get() = BridgeType.entries.filter { it.nativeType in state.types }.toSet()

    /** Adds the records of a [HealthConnectBridge.readPage] page, so that their deletion is reported later. */
    fun remember(type: BridgeType, page: BridgePage): ChangeTracking {
        val old = state.types[type.nativeType] ?: return this
        return with(type, old.copy(delivered = old.delivered + page.records.map(::recordId)))
    }

    /** For app-private storage. */
    fun encode(): String = json.encodeToString(State.serializer(), state)

    /** Leaves out the tokens and IDs, so that logging this object cannot reveal them. */
    override fun toString(): String = "ChangeTracking(types=$types)"

    internal fun matches(selection: String): Boolean = state.selection == selection

    internal fun token(type: BridgeType): String? = state.types[type.nativeType]?.token

    internal fun isDelivered(type: BridgeType, id: String): Boolean = id in state.types[type.nativeType]?.delivered.orEmpty()

    internal fun start(type: BridgeType, token: String): ChangeTracking = with(type, TypeState(token))

    internal fun advance(type: BridgeType, token: String, page: BridgePage): ChangeTracking {
        val old = state.types.getValue(type.nativeType)
        return with(type, TypeState(token, old.delivered + page.records.map(::recordId) - page.deletedRecordIds.toSet()))
    }

    internal fun without(type: BridgeType): ChangeTracking =
        ChangeTracking(state.copy(types = state.types - type.nativeType))

    private fun with(type: BridgeType, value: TypeState): ChangeTracking =
        ChangeTracking(state.copy(types = state.types + (type.nativeType to value)))

    companion object {
        private const val VERSION = 1
        private val json = Json { encodeDefaults = true }

        /** Null if the text is damaged or from another version. Start tracking again in that case. */
        fun decode(text: String): ChangeTracking? = try {
            json.decodeFromString(State.serializer(), text).takeIf { it.version == VERSION }?.let(::ChangeTracking)
        } catch (_: SerializationException) { // its message quotes the input
            null
        } catch (_: IllegalArgumentException) {
            null
        }

        internal fun empty(selection: String) = ChangeTracking(State(VERSION, selection, emptyMap()))

        /** One-way fingerprint of who the data is for and which sources are allowed. */
        internal fun selection(connection: HandoffScope, origins: OriginPolicy): String {
            val parts = listOf(connection.tenantId, connection.subjectId, connection.consentGrantId) + origins.allowed.sorted()
            val text = parts.joinToString("") { "${it.length}:$it" } // lengths keep "ab"+"c" apart from "a"+"bc"
            return MessageDigest.getInstance("SHA-256").digest(text.toByteArray()).joinToString("") { "%02x".format(it) }
        }

        /** A heart-rate series is handed over as `<id>/<index>`; Health Connect deletes it as `<id>`. */
        private fun recordId(record: NativeRecord): String = record.source_record_id.substringBefore('/')
    }
}

/**
 * One page of changes for one type. Deliver [page], then keep [tracking] in place of the old one. If [hasMore], call
 * again with [tracking].
 */
class TrackedChanges(val page: BridgePage, val tracking: ChangeTracking, val hasMore: Boolean = false)
