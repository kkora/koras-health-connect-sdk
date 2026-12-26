package com.koras.healthconnect.testapp

import android.app.AlertDialog
import android.os.Bundle
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.health.connect.client.PermissionController
import androidx.lifecycle.lifecycleScope
import com.koras.healthconnect.bridge.Availability
import com.koras.healthconnect.bridge.BridgePage
import com.koras.healthconnect.bridge.BridgeType
import com.koras.healthconnect.bridge.ChangeTracking
import com.koras.healthconnect.bridge.HandoffScope
import com.koras.healthconnect.bridge.HandoffSigner
import com.koras.healthconnect.bridge.HealthConnectBridge
import com.koras.healthconnect.bridge.HealthConnectBridgeException
import com.koras.healthconnect.bridge.NativePhoneResult
import com.koras.healthconnect.bridge.NativePhoneSource
import com.koras.healthconnect.bridge.NativeRecord
import com.koras.healthconnect.bridge.OriginPolicy
import com.koras.healthconnect.bridge.ReadStatus
import java.security.SecureRandom
import java.time.Duration
import java.time.Instant
import kotlinx.coroutines.launch

/** Shows availability, permission state and record counts. Never shows, logs or stores a health value. */
class MainActivity : ComponentActivity() {
    private val boxes = mutableMapOf<BridgeType, CheckBox>()
    private lateinit var origin: EditText
    private lateinit var nativePhone: CheckBox
    private lateinit var output: TextView
    private var busy = false
    private val request = registerForActivityResult(PermissionController.createRequestPermissionResultContract()) {
        report("Permission sheet closed: ${it.size} granted")
        refresh()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val column = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        column.addView(TextView(this).apply { setText(R.string.intro) })
        BridgeType.entries.forEach { type ->
            boxes[type] = CheckBox(this).apply { text = type.nativeType }.also(column::addView)
        }
        origin = EditText(this).apply { setHint(R.string.origin_hint) }.also(column::addView)
        nativePhone = CheckBox(this).apply {
            setText(R.string.native_source)
            setOnClickListener { if (isChecked) askForNativePhone() }
        }.also(column::addView)
        column.addView(button(R.string.request) { request.launch(HealthConnectBridge.permissionsToRequest(selected())) })
        column.addView(button(R.string.read, ::read))
        column.addView(button(R.string.track_start, ::startTracking))
        column.addView(button(R.string.track_read, ::readChanges))
        column.addView(button(R.string.track_reset, ::resetTracking))
        column.addView(button(R.string.seal, ::sealSynthetic))
        output = TextView(this).also(column::addView)
        column.addView(TextView(this).apply { setText(R.string.cleanup) })
        setContentView(ScrollView(this).apply {
            fitsSystemWindows = true
            addView(column)
        })
        refresh()
    }

    private fun button(label: Int, action: () -> Unit) = Button(this).apply {
        setText(label)
        setOnClickListener { action() }
    }

    private fun selected() = boxes.filterValues { it.isChecked }.keys

    private fun report(line: String) = output.append(line + "\n")

    /** The box stays ticked only after an explicit yes. The choice is not stored. */
    private fun askForNativePhone() {
        nativePhone.isChecked = false
        AlertDialog.Builder(this)
            .setTitle(R.string.native_title)
            .setMessage(R.string.native_consent)
            .setPositiveButton(R.string.native_agree) { _, _ -> nativePhone.isChecked = true }
            .setNegativeButton(R.string.native_decline, null)
            .show()
    }

    /** Null unless the box is ticked and the phone can be used. Says why not, never the identifier. */
    private suspend fun nativeSource(): NativePhoneSource? {
        if (!nativePhone.isChecked) return null
        return when (val result = NativePhoneSource.resolve(this)) {
            is NativePhoneResult.Available -> result.source.also {
                report("Phone source: available for ${it.types.joinToString { type -> type.nativeType }.ifEmpty { "no listed type" }}")
            }
            NativePhoneResult.Unsupported -> null.also { report("Phone source: not supported on this phone") }
            NativePhoneResult.PermissionRequired -> null.also { report("Phone source: needs a read permission first") }
            NativePhoneResult.Failed -> null.also { report("Phone source: lookup failed, try again") }
        }
    }

    private fun bridge(phone: NativePhoneSource? = null): HealthConnectBridge? =
        HealthConnectBridge.create(this, OriginPolicy(listOf(origin.text.toString()), phone))

    private fun refresh() {
        val state = HealthConnectBridge.availability(this)
        report("Health Connect: $state")
        if (state != Availability.AVAILABLE) return
        lifecycleScope.launch {
            try {
                val bridge = bridge() ?: return@launch
                bridge.permissions().forEach { report("${it.native_type}: granted=${it.granted}") }
                val scopes = bridge.scopes()
                report("Older history: ${scopes.history}, background: ${scopes.background}")
            } catch (error: HealthConnectBridgeException) {
                report("Permissions: ${error.reason}")
            }
        }
    }

    /** Runs [action] for each ticked type. One tap at a time: overlapping reads would overwrite each other's tracking. */
    private fun forSelected(
        before: suspend (HealthConnectBridge) -> Unit = {},
        after: () -> Unit = {},
        action: suspend (HealthConnectBridge, BridgeType) -> Unit,
    ) {
        val types = selected()
        if (types.isEmpty()) return report("Select at least one type")
        if (busy) return
        busy = true
        lifecycleScope.launch {
            try {
                val bridge = bridge(nativeSource()) ?: return@launch report("Health Connect is not available")
                try {
                    before(bridge)
                } catch (error: HealthConnectBridgeException) {
                    return@launch report("Change tracking: ${error.reason}")
                }
                for (type in types) {
                    try {
                        action(bridge, type)
                    } catch (error: HealthConnectBridgeException) {
                        report("${type.nativeType}: ${error.reason}")
                    }
                }
                after()
            } finally {
                busy = false
            }
        }
    }

    private fun read() = forSelected { bridge, type ->
        val (status, count) = readWindow(bridge, type) {}
        report("${type.nativeType}: ${describe(status, count)}")
    }

    private suspend fun readWindow(bridge: HealthConnectBridge, type: BridgeType, onPage: (BridgePage) -> Unit): Pair<ReadStatus, Int> {
        val end = Instant.now()
        var token: String? = null
        var count = 0
        var status: ReadStatus? = null
        do {
            val page = bridge.readPage(type, end.minus(Duration.ofDays(7)), end, pageToken = token)
            onPage(page)
            count += page.records.size
            status = status ?: page.status
            token = page.nextPageToken
        } while (token != null)
        return checkNotNull(status) to count
    }

    /** Tokens first, then the window, so that nothing between the two is missed. */
    private fun startTracking() {
        // Kept only once every window was read: with an incomplete starting point, later counts would be wrong.
        var pending: ChangeTracking? = null
        forSelected(
            before = {
                tracking = null
                pending = it.startTracking(connection, selected())
            },
            after = {
                tracking = pending
                if (pending == null) report("Change tracking not started, try again")
            },
        ) { bridge, type ->
            val (status, count) = try {
                readWindow(bridge, type) { page -> pending = pending?.remember(type, page) }
            } catch (error: HealthConnectBridgeException) {
                pending = null
                throw error
            }
            val started = type in pending?.types.orEmpty()
            report("${type.nativeType}: ${if (started) "tracking started, " else "not tracked, "}${describe(status, count)}")
        }
    }

    private fun readChanges() = forSelected { bridge, type ->
        var current = tracking ?: return@forSelected report("${type.nativeType}: tracking not started")
        var changed = 0
        var deleted = 0
        do {
            val result = bridge.changes(connection, current, type)
            current = result.tracking
            tracking = current
            changed += result.page.records.size
            deleted += result.page.deletedRecordIds.size
            if (result.page.status != ReadStatus.READ) {
                return@forSelected report("${type.nativeType}: ${describe(result.page.status, 0)}")
            }
        } while (result.hasMore)
        report("${type.nativeType}: $changed new or changed, $deleted deleted")
    }

    private fun resetTracking() {
        if (busy) return // a running read would put its tracking back
        tracking = null
        report("Change tracking reset")
    }

    private fun describe(status: ReadStatus, count: Int): String = when (status) {
        ReadStatus.PERMISSION_DENIED -> "permission denied, nothing read"
        ReadStatus.NO_SOURCE_ALLOWED -> "no source allowed, nothing read"
        ReadStatus.NOT_PROVIDED_BY_PHONE -> "not provided by this phone"
        ReadStatus.DEVICE_UNSUPPORTED -> "device not supported"
        ReadStatus.NOT_TRACKED -> "tracking not started"
        ReadStatus.SELECTION_CHANGED -> "source changed, start tracking again"
        ReadStatus.TRACKING_EXPIRED -> "tracking expired, start tracking again"
        ReadStatus.READ -> if (count == 0) "read, 0 records from the allowed source" else "$count record(s) from the allowed source"
    }

    /** Synthetic data and a throw-away key: checks encoding and signing on this device without any health data. */
    private fun sealSynthetic() {
        val key = ByteArray(32).also(SecureRandom()::nextBytes)
        val record = NativeRecord(
            native_type = BridgeType.STEPS.nativeType, source_record_id = "synthetic", start = "2026-05-31T08:00:00+02:00",
            value = 1.0, unit = "count", source_origin = "com.example.synthetic",
        )
        val envelope = HandoffSigner.envelopes(HealthConnectBridge.PLATFORM, connection, emptyList(), BridgePage(listOf(record)))
        val sealed = HandoffSigner.seal(envelope.single(), key)
        val valid = HandoffSigner.sign(sealed.payload, key) == sealed.signature
        report("Synthetic envelope: ${sealed.payload.size} bytes, signature valid=$valid")
    }

    private companion object {
        val connection = HandoffScope("synthetic", "synthetic", "synthetic")

        /** In memory only, so it survives a screen rotation but not the end of the app. */
        var tracking: ChangeTracking? = null
    }
}
