package com.koras.healthconnect.testwriter

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.records.metadata.Metadata
import java.time.Instant
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

/** Adds one synthetic step record, or deletes the one given. Answers with its ID, so the test can follow it. */
class WriterReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (Build.HARDWARE != "ranchu") return // never on a person's phone
        val pending = goAsync()
        CoroutineScope(Dispatchers.Default).launch {
            try {
                val client = HealthConnectClient.getOrCreate(context)
                val id = when (intent.action) {
                    "insert" -> client.insertRecords(listOf(synthetic())).recordIdsList.single()
                    "delete" -> requireNotNull(intent.getStringExtra("id")).also {
                        client.deleteRecords(StepsRecord::class, listOf(it), emptyList())
                    }
                    else -> return@launch
                }
                pending.setResult(1, id, null)
            } finally {
                pending.finish()
            }
        }
    }

    private fun synthetic(): StepsRecord {
        val now = Instant.now()
        return StepsRecord(now.minusSeconds(120), null, now.minusSeconds(60), null, 7, Metadata.manualEntry())
    }
}
