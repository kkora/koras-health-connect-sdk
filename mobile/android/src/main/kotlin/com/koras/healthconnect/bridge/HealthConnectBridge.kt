package com.koras.healthconnect.bridge

import android.content.Context
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.HeartRateRecord
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.request.ChangesTokenRequest

/**
 * Reads only granted record types. Never assumes background or history permissions: history beyond the
 * platform default window requires PERMISSION_READ_HEALTH_DATA_HISTORY, checked explicitly by the app.
 */
class HealthConnectBridge(private val context: Context) {
    val supportedTypes = mapOf(
        "HeartRateRecord" to HeartRateRecord::class,
        "StepsRecord" to StepsRecord::class,
    )

    fun availability(): Int = HealthConnectClient.getSdkStatus(context)

    fun deviceSupported(): Boolean = availability() == HealthConnectClient.SDK_AVAILABLE

    suspend fun grantedPermissions(): List<PermissionGrant> {
        val client = HealthConnectClient.getOrCreate(context)
        val granted = client.permissionController.getGrantedPermissions()
        return supportedTypes.map { (name, cls) ->
            PermissionGrant(native_type = name, granted = HealthPermission.getReadPermission(cls) in granted)
        }
    }

    /** Change tokens expire; an expired token must be reported (change_token_expired = true) and trigger a resync. */
    suspend fun changesToken(): String {
        val client = HealthConnectClient.getOrCreate(context)
        return client.getChangesToken(ChangesTokenRequest(recordTypes = supportedTypes.values.toSet()))
    }
}
