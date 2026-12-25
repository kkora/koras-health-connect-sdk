package com.koras.healthconnect.bridge

import androidx.health.connect.client.records.ActiveCaloriesBurnedRecord
import androidx.health.connect.client.records.ExerciseSessionRecord
import androidx.health.connect.client.records.HeartRateRecord
import androidx.health.connect.client.records.HeartRateVariabilityRmssdRecord
import androidx.health.connect.client.records.OxygenSaturationRecord
import androidx.health.connect.client.records.Record
import androidx.health.connect.client.records.RestingHeartRateRecord
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.records.Vo2MaxRecord
import java.time.Duration
import java.time.Instant
import java.time.ZoneOffset
import kotlin.reflect.KClass

/** The Health Connect types this bridge reads. [nativeType] is the contract's identifier. */
enum class BridgeType(val nativeType: String, val recordClass: KClass<out Record>) {
    HEART_RATE("HeartRateRecord", HeartRateRecord::class),
    RESTING_HEART_RATE("RestingHeartRateRecord", RestingHeartRateRecord::class),
    STEPS("StepsRecord", StepsRecord::class),
    OXYGEN_SATURATION("OxygenSaturationRecord", OxygenSaturationRecord::class),
    HRV_RMSSD("HeartRateVariabilityRmssdRecord", HeartRateVariabilityRmssdRecord::class),
    VO2_MAX("Vo2MaxRecord", Vo2MaxRecord::class),
    ACTIVE_CALORIES("ActiveCaloriesBurnedRecord", ActiveCaloriesBurnedRecord::class),
    RUNNING("ExerciseSessionRecord.running", ExerciseSessionRecord::class),
}

internal object HealthConnectMapper {
    /**
     * Converts one platform record; empty if it is not a supported type (for example a cycling session).
     *
     * A [HeartRateRecord] is a series, so it becomes one contract record per sample with the ID `<record id>/<index>`.
     * Health Connect reports deletions by `<record id>` only.
     */
    fun map(record: Record, runningDistanceMeters: Double? = null): List<NativeRecord> = when (record) {
        is HeartRateRecord -> record.samples.mapIndexed { index, sample ->
            point(record, BridgeType.HEART_RATE, sample.time, record.startZoneOffset, sample.beatsPerMinute.toDouble(), "bpm")
                .copy(source_record_id = "${record.metadata.id}/$index")
        }
        is RestingHeartRateRecord -> listOf(
            point(record, BridgeType.RESTING_HEART_RATE, record.time, record.zoneOffset, record.beatsPerMinute.toDouble(), "bpm"),
        )
        is OxygenSaturationRecord -> listOf(
            point(record, BridgeType.OXYGEN_SATURATION, record.time, record.zoneOffset, record.percentage.value, "%"),
        )
        is HeartRateVariabilityRmssdRecord -> listOf(
            point(record, BridgeType.HRV_RMSSD, record.time, record.zoneOffset, record.heartRateVariabilityMillis, "hrv_ms"),
        )
        is Vo2MaxRecord -> listOf(
            point(record, BridgeType.VO2_MAX, record.time, record.zoneOffset, record.vo2MillilitersPerMinuteKilogram, "mL/kg/min"),
        )
        is StepsRecord -> listOf(
            point(record, BridgeType.STEPS, record.startTime, record.startZoneOffset, record.count.toDouble(), "count")
                .copy(end = record.endTime.toHandoffTimestamp(record.endZoneOffset)),
        )
        is ActiveCaloriesBurnedRecord -> listOf(
            point(record, BridgeType.ACTIVE_CALORIES, record.startTime, record.startZoneOffset, record.energy.inKilocalories, "kcal")
                .copy(end = record.endTime.toHandoffTimestamp(record.endZoneOffset)),
        )
        is ExerciseSessionRecord -> if (!isRunning(record)) emptyList() else listOf(
            point(record, BridgeType.RUNNING, record.startTime, record.startZoneOffset, runningDistanceMeters, "m").copy(
                end = record.endTime.toHandoffTimestamp(record.endZoneOffset),
                duration_seconds = Duration.between(record.startTime, record.endTime).toMillis() / 1000.0,
            ),
        )
        else -> emptyList()
    }

    fun isRunning(record: ExerciseSessionRecord): Boolean =
        record.exerciseType == ExerciseSessionRecord.EXERCISE_TYPE_RUNNING ||
            record.exerciseType == ExerciseSessionRecord.EXERCISE_TYPE_RUNNING_TREADMILL

    private fun point(
        record: Record,
        type: BridgeType,
        time: Instant,
        offset: ZoneOffset?,
        value: Double?,
        unit: String,
    ) = NativeRecord(
        native_type = type.nativeType,
        source_record_id = record.metadata.id,
        source_version = record.metadata.clientRecordVersion.takeIf { it > 0 }?.toString(),
        start = time.toHandoffTimestamp(offset),
        value = value,
        unit = unit.takeIf { value != null },
        source_origin = record.metadata.dataOrigin.packageName,
    )
}
