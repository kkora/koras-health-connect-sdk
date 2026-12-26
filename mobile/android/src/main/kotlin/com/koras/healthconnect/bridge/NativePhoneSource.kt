package com.koras.healthconnect.bridge

import android.content.Context
import android.health.connect.DeviceDataSource
import android.health.connect.HealthConnectException
import android.health.connect.HealthConnectManager
import android.os.Build
import android.os.OutcomeReceiver
import android.os.ext.SdkExtensions
import androidx.annotation.RequiresApi
import androidx.annotation.RequiresExtension
import java.time.Duration
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withTimeoutOrNull

/** Why the phone's own data source can or cannot be used. */
sealed interface NativePhoneResult {
    class Available(val source: NativePhoneSource) : NativePhoneResult

    /** Needs Android 14 or later with SDK extension 22, and a platform that offers the lookup. */
    data object Unsupported : NativePhoneResult

    /** Health Connect answers only apps that hold at least one read permission. */
    data object PermissionRequired : NativePhoneResult

    /** The lookup failed or took too long. Try again later. */
    data object Failed : NativePhoneResult
}

/**
 * The phone itself as a source of records, for example its built-in step counter.
 *
 * Health Connect names it with an identifier that differs per phone and per app, so it must be looked up and never
 * hard-coded. It is used on the device only: records leave the phone with [HANDOFF_ORIGIN] instead. Pass the source to
 * [OriginPolicy] only after the user has chosen it.
 *
 * https://developer.android.com/health-and-fitness/health-connect/read-data
 */
class NativePhoneSource internal constructor(
    internal val packageName: String,
    /** Types the phone says it provides. */
    val types: Set<BridgeType>,
) {
    /** Leaves the identifier out, so that logging this object cannot reveal it. */
    override fun toString(): String = "NativePhoneSource(types=$types)"

    internal class Lookup(val packageName: String, val recordNames: Set<String>)

    internal class LookupException(val errorCode: Int) : Exception()

    companion object {
        /** What the receiver sees, and has to allow, for records from the phone itself. */
        const val HANDOFF_ORIGIN = "com.android.healthconnect.phone"
        private const val MIN_EXTENSION = 22
        private val TIMEOUT: Duration = Duration.ofSeconds(10)

        /** Looks up the phone this app runs on. Reads no health records. */
        suspend fun resolve(context: Context): NativePhoneResult {
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.UPSIDE_DOWN_CAKE ||
                SdkExtensions.getExtensionVersion(Build.VERSION_CODES.UPSIDE_DOWN_CAKE) < MIN_EXTENSION
            ) {
                return NativePhoneResult.Unsupported
            }
            val manager = context.getSystemService(HealthConnectManager::class.java) ?: return NativePhoneResult.Unsupported
            return resolve { platformLookup(context, manager) }
        }

        internal suspend fun resolve(lookup: suspend () -> Lookup): NativePhoneResult = try {
            withTimeoutOrNull(TIMEOUT.toMillis()) { lookup() }?.let(::accept) ?: NativePhoneResult.Failed
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: SecurityException) {
            NativePhoneResult.PermissionRequired
        } catch (error: LookupException) {
            when (error.errorCode) {
                HealthConnectException.ERROR_SECURITY -> NativePhoneResult.PermissionRequired
                HealthConnectException.ERROR_UNSUPPORTED_OPERATION -> NativePhoneResult.Unsupported
                else -> NativePhoneResult.Failed
            }
        } catch (_: LinkageError) { // the extension level promises the call, but this build does not have it
            NativePhoneResult.Unsupported
        } catch (_: RuntimeException) { // the platform's message is dropped, as everywhere in this bridge
            NativePhoneResult.Failed
        }

        /** An identifier that is malformed or belongs to a held provider is refused, whoever reports it. */
        private fun accept(found: Lookup): NativePhoneResult =
            if (!OriginPolicy.isUsable(found.packageName)) NativePhoneResult.Failed
            else NativePhoneResult.Available(
                NativePhoneSource(
                    found.packageName,
                    BridgeType.entries.filter { it.nativeType.substringBefore('.') in found.recordNames }.toSet(),
                ),
            )

        @RequiresApi(Build.VERSION_CODES.UPSIDE_DOWN_CAKE)
        @RequiresExtension(extension = Build.VERSION_CODES.UPSIDE_DOWN_CAKE, version = MIN_EXTENSION)
        private suspend fun platformLookup(context: Context, manager: HealthConnectManager): Lookup =
            suspendCancellableCoroutine { waiting ->
                manager.getCurrentDeviceDataSource(
                    context.mainExecutor,
                    object : OutcomeReceiver<DeviceDataSource, HealthConnectException> {
                        override fun onResult(result: DeviceDataSource) = waiting.resume(
                            Lookup(
                                result.deviceDataOrigin.packageName.orEmpty(),
                                result.deviceDataTypeSources.map { it.dataType.simpleName }.toSet(),
                            ),
                        )

                        override fun onError(error: HealthConnectException) =
                            waiting.resumeWithException(LookupException(error.errorCode))
                    },
                )
            }
    }
}
