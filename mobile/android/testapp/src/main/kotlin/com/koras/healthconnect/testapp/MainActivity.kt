package com.koras.healthconnect.testapp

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
import com.koras.healthconnect.bridge.HandoffScope
import com.koras.healthconnect.bridge.HandoffSigner
import com.koras.healthconnect.bridge.HealthConnectBridge
import com.koras.healthconnect.bridge.HealthConnectBridgeException
import com.koras.healthconnect.bridge.NativeRecord
import com.koras.healthconnect.bridge.OriginPolicy
import java.security.SecureRandom
import java.time.Duration
import java.time.Instant
import kotlinx.coroutines.launch

/** Shows availability, permission state and record counts. Never shows, logs or stores a health value. */
class MainActivity : ComponentActivity() {
    private val boxes = mutableMapOf<BridgeType, CheckBox>()
    private lateinit var origin: EditText
    private lateinit var output: TextView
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
        column.addView(button(R.string.request) { request.launch(HealthConnectBridge.permissionsToRequest(selected())) })
        column.addView(button(R.string.read, ::read))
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

    private fun bridge(): HealthConnectBridge? = HealthConnectBridge.create(this, OriginPolicy(listOf(origin.text.toString())))

    private fun refresh() {
        val state = HealthConnectBridge.availability(this)
        report("Health Connect: $state")
        if (state != Availability.AVAILABLE) return
        lifecycleScope.launch {
            try {
                bridge()?.permissions()?.forEach { report("${it.native_type}: granted=${it.granted}") }
            } catch (error: HealthConnectBridgeException) {
                report("Permissions: ${error.reason}")
            }
        }
    }

    private fun read() {
        val bridge = bridge() ?: return report("Health Connect is not available")
        val end = Instant.now()
        lifecycleScope.launch {
            for (type in selected()) {
                try {
                    var token: String? = null
                    var count = 0
                    do {
                        val page = bridge.readPage(type, end.minus(Duration.ofDays(7)), end, pageToken = token)
                        count += page.records.size
                        token = page.nextPageToken
                    } while (token != null)
                    report("${type.nativeType}: $count record(s) from the allowed app")
                } catch (error: HealthConnectBridgeException) {
                    report("${type.nativeType}: ${error.reason}")
                }
            }
        }
    }

    /** Synthetic data and a throw-away key: checks encoding and signing on this device without any health data. */
    private fun sealSynthetic() {
        val key = ByteArray(32).also(SecureRandom()::nextBytes)
        val record = NativeRecord(
            native_type = BridgeType.STEPS.nativeType, source_record_id = "synthetic", start = "2026-05-31T08:00:00+02:00",
            value = 1.0, unit = "count", source_origin = "com.example.synthetic",
        )
        val scope = HandoffScope("synthetic", "synthetic", "synthetic")
        val envelope = HandoffSigner.envelopes(HealthConnectBridge.PLATFORM, scope, emptyList(), BridgePage(listOf(record)))
        val sealed = HandoffSigner.seal(envelope.single(), key)
        val valid = HandoffSigner.sign(sealed.payload, key) == sealed.signature
        report("Synthetic envelope: ${sealed.payload.size} bytes, signature valid=$valid")
    }
}
