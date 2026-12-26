#if targetEnvironment(simulator)
import HealthKit
import KorasHealthConnectBridge

/// Writes and deletes synthetic samples. Compiled for the simulator only, so a device build has no write path at all.
@MainActor
enum SimulatorSeed {
    private static let store = HKHealthStore()
    private static let steps = HKQuantityType(.stepCount), heart = HKQuantityType(.heartRate)
    private static var written: [HKSample] = []

    /// One step sample and two heart-rate samples.
    static func write() async throws -> String {
        try await store.requestAuthorization(toShare: [steps, heart], read: [steps, heart])
        let start = Date() - 3600, zone = [HKMetadataKeyTimeZone: "Europe/Berlin"]
        let bpm = HKUnit.count().unitDivided(by: .minute())
        var samples = [HKQuantitySample(
            type: steps, quantity: HKQuantity(unit: .count(), doubleValue: 4200), start: start, end: start + 1800, metadata: zone)]
        samples += [61, 63].enumerated().map { index, beats in
            let time = start + Double(index) * 60
            return HKQuantitySample(
                type: heart, quantity: HKQuantity(unit: bpm, doubleValue: beats), start: time, end: time, metadata: zone)
        }
        try await store.save(samples)
        written += samples
        return "Seeded \(samples.count)"
    }

    /// Only what this app wrote since it was started.
    static func delete() async throws -> String {
        let count = written.count
        try await store.delete(written)
        written = []
        return "Deleted \(count)"
    }

    /// Reads one sample per page from the agreed sources, once directly and once after storing and loading the choice.
    static func check(_ agreed: [HealthSource], _ connection: HandoffScope) async throws -> String {
        let end = Date(), loaded = try agreed.compactMap { HealthSource.decode(try $0.encode()) }
        var results: [Set<String>] = []
        for sources in [agreed, loaded] {
            let bridge = HealthKitBridge(connection: connection, origins: OriginPolicy(sources: sources))
            var (ids, token, pages): (Set<String>, Data?, Int) = ([], nil, 0)
            repeat {
                let page = try await bridge.readPage(.heartRate, from: end - 86_400, to: end, pageToken: token, limit: 1)
                (token, pages) = (page.nextPageToken, pages + 1)
                ids.formUnion(page.records.map(\.source_record_id))
            } while token != nil && pages < 20
            results.append(ids)
        }
        let long = try await HealthKitBridge(connection: connection, origins: OriginPolicy(sources: agreed))
            .readPage(.heartRate, from: end - 90 * 86_400, to: end)
        return "limited history noticed: \(long.readableFrom != nil), "
            + "paged \(results[0].count) one by one, same after loading the choice: \(results[0] == results[1])"
    }
}
#endif
