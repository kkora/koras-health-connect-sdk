import Foundation
import HealthKit

/// Reads only explicitly authorized types on supported devices and emits handoff envelopes.
/// HealthKit never reveals whether *read* access was denied; types without data are treated as "no export".
public final class HealthKitBridge {
    public static let supportedTypes: [String: HKSampleType] = [
        "HKQuantityTypeIdentifierHeartRate": HKQuantityType(.heartRate),
        "HKQuantityTypeIdentifierRestingHeartRate": HKQuantityType(.restingHeartRate),
        "HKQuantityTypeIdentifierStepCount": HKQuantityType(.stepCount),
        "HKQuantityTypeIdentifierOxygenSaturation": HKQuantityType(.oxygenSaturation),
    ]

    private let store = HKHealthStore()
    public init() {}

    public var deviceSupported: Bool { HKHealthStore.isHealthDataAvailable() }

    /// Presents the system permission sheet for the requested types only.
    public func requestAuthorization(for identifiers: [String]) async throws {
        let types = Set(identifiers.compactMap { Self.supportedTypes[$0] })
        try await store.requestAuthorization(toShare: [], read: types)
    }

    /// Bounded, paged read for one type. The caller builds the envelope, signs it and sends it to its backend.
    public func readPage(identifier: String, from start: Date, to end: Date, limit: Int) async throws -> [NativeRecord] {
        guard deviceSupported, let type = Self.supportedTypes[identifier] as? HKQuantityType else { return [] }
        let predicate = HKQuery.predicateForSamples(withStart: start, end: end)
        let descriptor = HKSampleQueryDescriptor(predicates: [.quantitySample(type: type, predicate: predicate)],
                                                 sortDescriptors: [SortDescriptor(\.startDate)], limit: limit)
        let samples = try await descriptor.result(for: store)
        return samples.map { s in
            NativeRecord(native_type: identifier, source_record_id: s.uuid.uuidString, source_version: nil,
                         start: s.startDate, end: s.endDate == s.startDate ? nil : s.endDate,
                         value: Self.value(s, identifier), unit: Self.unit(identifier), duration_seconds: nil)
        }
    }

    static func unit(_ identifier: String) -> String {
        switch identifier {
        case "HKQuantityTypeIdentifierStepCount": return "count"
        case "HKQuantityTypeIdentifierOxygenSaturation": return "%"
        default: return "bpm"
        }
    }

    static func value(_ s: HKQuantitySample, _ identifier: String) -> Double {
        switch identifier {
        case "HKQuantityTypeIdentifierStepCount": return s.quantity.doubleValue(for: .count())
        case "HKQuantityTypeIdentifierOxygenSaturation": return s.quantity.doubleValue(for: .percent()) * 100
        default: return s.quantity.doubleValue(for: HKUnit.count().unitDivided(by: .minute()))
        }
    }
}
