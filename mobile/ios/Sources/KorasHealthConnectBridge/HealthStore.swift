import Foundation
import HealthKit

/// A sample with the exact identifier of its source.
struct StoredSample: Sendable {
    let origin: String
    let sample: HKSample
}

/// Withheld identifiers are only counted. They never leave the bridge.
struct StoredSources: Sendable {
    var usable: [HealthSource] = []
    var withheld: Set<String> = []
}

struct StoreChanges: Sendable {
    var added: [StoredSample] = []
    var deleted: [UUID] = []
    var anchor = Data()
}

/// The few HealthKit calls the bridge makes. Tests replace them, because sources cannot be faked in a real store.
protocol HealthStoreReading: Sendable {
    var isAvailable: Bool { get }
    /// The app this code runs in. It can always read what it wrote itself, whatever the user allowed.
    var ownIdentifier: String { get }
    func sources(of type: BridgeType) async throws -> StoredSources
    /// If the user shares only recent history: the date before which nothing can be read. Known from iOS 27 on.
    func historyLimit(of type: BridgeType) async throws -> Date?
    /// Whether at least one sample of `sources` can be read in the window.
    func hasSamples(of type: BridgeType, from sources: [HealthSource], start: Date, end: Date?) async throws -> Bool
    /// Samples of `sources` only, but deletions of every app and from any time: HealthKit filters neither (seen on iOS 27.3,
    /// not documented).
    func changes(
        of type: BridgeType, from sources: [HealthSource], start: Date, end: Date?, anchor: Data?, limit: Int
    ) async throws -> StoreChanges
}

struct LiveHealthStore: HealthStoreReading {
    let store: HKHealthStore

    var isAvailable: Bool { HKHealthStore.isHealthDataAvailable() }

    var ownIdentifier: String { HKSource.default().bundleIdentifier }

    func historyLimit(of type: BridgeType) async throws -> Date? {
        guard #available(iOS 27.0, watchOS 27.0, macOS 27.0, *) else { return nil }
        return try await store.earliestAuthorizedSampleDate(for: type.readTypes).values.max()
    }

    func sources(of type: BridgeType) async throws -> StoredSources {
        let all = try await HKSourceQueryDescriptor(predicate: .sample(type: type.sampleType)).result(for: store)
        var found = StoredSources()
        for source in all {
            if let usable = HealthSource(source) { found.usable.append(usable) } else {
                found.withheld.insert(source.bundleIdentifier)
            }
        }
        return found
    }

    /// Refuses a list without sources: the query would have to be left unfiltered.
    private static func filter(_ sources: [HealthSource], _ start: Date, _ end: Date?) throws -> NSPredicate {
        let selected = Set(sources.compactMap(\.source))
        guard !selected.isEmpty, selected.count == sources.count else { throw HealthKitBridgeError.invalidRequest }
        return NSCompoundPredicate(andPredicateWithSubpredicates: [
            HKQuery.predicateForSamples(withStart: start, end: end), HKQuery.predicateForObjects(from: selected),
        ])
    }

    func hasSamples(of type: BridgeType, from sources: [HealthSource], start: Date, end: Date?) async throws -> Bool {
        let filter = try Self.filter(sources, start, end)
        let query = HKSampleQueryDescriptor(
            predicates: [.sample(type: type.sampleType, predicate: filter)], sortDescriptors: [], limit: 1)
        return try await !query.result(for: store).isEmpty
    }

    func changes(
        of type: BridgeType, from sources: [HealthSource], start: Date, end: Date?, anchor: Data?, limit: Int
    ) async throws -> StoreChanges {
        let filter = try Self.filter(sources, start, end)
        let query = HKAnchoredObjectQueryDescriptor(
            predicates: [.sample(type: type.sampleType, predicate: filter)], anchor: try anchor.map(Self.decode), limit: limit)
        let result = try await query.result(for: store)
        return StoreChanges(
            added: result.addedSamples.map { StoredSample(origin: $0.sourceRevision.source.bundleIdentifier, sample: $0) },
            deleted: result.deletedObjects.map(\.uuid),
            anchor: try NSKeyedArchiver.archivedData(withRootObject: result.newAnchor, requiringSecureCoding: true))
    }

    static func decode(_ anchor: Data) throws -> HKQueryAnchor {
        guard let value = try? NSKeyedUnarchiver.unarchivedObject(ofClass: HKQueryAnchor.self, from: anchor) else {
            throw HealthKitBridgeError.invalidAnchor
        }
        return value
    }
}
