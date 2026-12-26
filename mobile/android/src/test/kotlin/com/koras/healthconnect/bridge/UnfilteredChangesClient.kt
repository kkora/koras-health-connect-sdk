package com.koras.healthconnect.bridge

import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.request.ChangesTokenRequest
import androidx.health.connect.client.testing.FakeHealthConnectClient

/**
 * Google's fake refuses change tokens with an app filter. This one notes the request and then returns every app's
 * changes, so the tests show that the bridge keeps sources apart even if the service does not.
 */
class UnfilteredChangesClient(private val fake: FakeHealthConnectClient) : HealthConnectClient by fake {
    val requests = mutableListOf<ChangesTokenRequest>()

    override suspend fun getChangesToken(request: ChangesTokenRequest): String {
        requests += request
        return fake.getChangesToken(ChangesTokenRequest(request.recordTypes))
    }
}
