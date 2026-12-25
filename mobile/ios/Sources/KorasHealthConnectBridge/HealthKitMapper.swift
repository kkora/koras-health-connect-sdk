import Foundation
import HealthKit

/// The HealthKit types this bridge reads. Raw values are the contract's `native_type` identifiers.
public enum BridgeType: String, CaseIterable, Sendable {
    case heartRate = "HKQuantityTypeIdentifierHeartRate"
    case restingHeartRate = "HKQuantityTypeIdentifierRestingHeartRate"
    case stepCount = "HKQuantityTypeIdentifierStepCount"
    case oxygenSaturation = "HKQuantityTypeIdentifierOxygenSaturation"
    case heartRateVariability = "HKQuantityTypeIdentifierHeartRateVariabilitySDNN"
    case vo2Max = "HKQuantityTypeIdentifierVO2Max"
    case activeEnergy = "HKQuantityTypeIdentifierActiveEnergyBurned"
    case runningWorkout = "HKWorkoutTypeIdentifier.running"

    public var sampleType: HKSampleType {
        switch self {
        case .heartRate: return HKQuantityType(.heartRate)
        case .restingHeartRate: return HKQuantityType(.restingHeartRate)
        case .stepCount: return HKQuantityType(.stepCount)
        case .oxygenSaturation: return HKQuantityType(.oxygenSaturation)
        case .heartRateVariability: return HKQuantityType(.heartRateVariabilitySDNN)
        case .vo2Max: return HKQuantityType(.vo2Max)
        case .activeEnergy: return HKQuantityType(.activeEnergyBurned)
        case .runningWorkout: return HKWorkoutType.workoutType()
        }
    }

    /// Types to request. A workout's distance is a separate HealthKit permission.
    var readTypes: Set<HKObjectType> {
        self == .runningWorkout ? [sampleType, HKQuantityType(.distanceWalkingRunning)] : [sampleType]
    }

    /// HealthKit unit, factor to the contract unit, and contract unit name.
    var quantityUnit: (unit: HKUnit, factor: Double, name: String) {
        switch self {
        case .heartRate, .restingHeartRate: return (.count().unitDivided(by: .minute()), 1, "bpm")
        case .stepCount: return (.count(), 1, "count")
        case .oxygenSaturation: return (.percent(), 100, "%")  // HealthKit stores a fraction
        case .heartRateVariability: return (.secondUnit(with: .milli), 1, "hrv_ms")
        case .vo2Max:
            let perKilogramMinute = HKUnit.gramUnit(with: .kilo).unitMultiplied(by: .minute())
            return (HKUnit.literUnit(with: .milli).unitDivided(by: perKilogramMinute), 1, "mL/kg/min")
        case .activeEnergy: return (.kilocalorie(), 1, "kcal")
        case .runningWorkout: return (.meter(), 1, "m")
        }
    }
}

public enum HealthKitMapper {
    /// Converts one sample. Returns nil when the sample is not of `type` (for example a cycling workout).
    static func record(_ sample: HKSample, as type: BridgeType, origin: String) -> NativeRecord? {
        let (unit, factor, unitName) = type.quantityUnit
        var value: Double?
        var duration: Double?
        if type == .runningWorkout {
            guard let workout = sample as? HKWorkout, workout.workoutActivityType == .running else { return nil }
            // Nil when no distance was recorded or the user withheld it. HealthKit does not say which.
            value = workout.statistics(for: HKQuantityType(.distanceWalkingRunning))?.sumQuantity()?.doubleValue(for: unit)
            duration = workout.endDate.timeIntervalSince(workout.startDate)
        } else {
            guard let quantity = sample as? HKQuantitySample, quantity.quantityType == type.sampleType else { return nil }
            value = quantity.quantity.doubleValue(for: unit) * factor
        }
        let zone = (sample.metadata?[HKMetadataKeyTimeZone] as? String).flatMap(TimeZone.init(identifier:))
        return NativeRecord(
            native_type: type.rawValue,
            source_record_id: sample.uuid.uuidString,
            source_version: (sample.metadata?[HKMetadataKeySyncVersion] as? NSNumber)?.stringValue,
            start: HandoffTimestamp.string(sample.startDate, timeZone: zone),
            end: sample.endDate == sample.startDate ? nil : HandoffTimestamp.string(sample.endDate, timeZone: zone),
            value: value, unit: value == nil ? nil : unitName, duration_seconds: duration, source_origin: origin
        )
    }
}
