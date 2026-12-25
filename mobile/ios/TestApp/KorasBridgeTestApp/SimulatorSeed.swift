#if targetEnvironment(simulator)
import HealthKit
import KorasHealthConnectBridge

/// Writes three synthetic samples. Compiled for the simulator only, so a device build has no write path at all.
@MainActor
enum SimulatorSeed {
    private static let store = HKHealthStore()
    private static let zone = [HKMetadataKeyTimeZone: "Europe/Berlin"]
    private static var hearts: [HKSample] = []

    static func write() async throws {
        let steps = HKQuantityType(.stepCount), heart = HKQuantityType(.heartRate)
        try await store.requestAuthorization(toShare: [steps, heart], read: [heart])
        try await store.save(HKQuantitySample(
            type: steps, quantity: HKQuantity(unit: .count(), doubleValue: 4200), start: Date() - 3600,
            end: Date() - 1800, metadata: zone))
        try await writeHearts()
    }

    private static func writeHearts() async throws {
        let heart = HKQuantityType(.heartRate), bpm = HKUnit.count().unitDivided(by: .minute()), start = Date() - 3600
        hearts = [61, 63].enumerated().map { index, beats in
            let time = start + Double(index) * 60
            return HKQuantitySample(type: heart, quantity: HKQuantity(unit: bpm, doubleValue: beats), start: time, end: time,
                                    metadata: zone)
        }
        try await store.save(hearts)
    }

    /// Exercises paging, origin filtering and deletions with the two seeded heart-rate samples, then seeds two new ones.
    static func check(origin: String) async throws -> String {
        let end = Date(), start = end - 86_400
        let own = HealthKitBridge(origins: OriginPolicy(allowedOrigins: [origin]))
        let stranger = HealthKitBridge(origins: OriginPolicy(allowedOrigins: ["com.unknown.app"]))
        var (ids, pages, more): (Set<String>, Int, Bool) = ([], 0, true)
        var anchor: Data?
        while more && pages < 10 {
            let page = try await own.readPage(.heartRate, from: start, to: end, anchor: anchor, limit: 1)
            (anchor, more, pages) = (page.anchor, page.hasMore, pages + 1)
            ids.formUnion(page.records.map(\.source_record_id))
        }
        let refused = try await stranger.readPage(.heartRate, from: start, to: end)
        try await store.delete(hearts)
        let after = try await own.readPage(.heartRate, from: start, to: end, anchor: anchor)
        let deleted = Set(after.deletedRecordIDs)
        try await writeHearts()
        return "paged \(ids.count) in \(pages) pages, refused \(refused.excludedByOrigin) of "
            + "\(refused.records.count + refused.excludedByOrigin), deleted \(deleted == ids ? "both" : "wrong")"
    }
}
#endif
