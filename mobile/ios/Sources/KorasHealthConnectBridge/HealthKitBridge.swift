import Foundation
import HealthKit

public enum HealthKitBridgeError: Error, Equatable {
    /// Health data is unavailable on this device (for example an iPad without Health).
    case deviceUnsupported
    /// The app has not asked for this type yet. This is not a denial: HealthKit never reports read denials.
    case authorizationNotRequested
    /// The device is locked, so the health database is encrypted.
    case deviceLocked
    /// The app is missing the HealthKit entitlement or a usage description.
    case notEntitled
    case invalidRequest
    case timedOut
    /// `HKError` code of any other HealthKit failure. No message is kept: it may describe the user's data.
    case healthKit(code: Int)
    /// Any other system failure, also without its message.
    case unexpected

    static func translate(_ error: Error) -> Error {
        if error is CancellationError || error is HealthKitBridgeError { return error }
        guard let error = error as? HKError else { return Self.unexpected }
        switch error.code {
        case .errorHealthDataUnavailable, .errorHealthDataRestricted: return Self.deviceUnsupported
        case .errorAuthorizationNotDetermined: return Self.authorizationNotRequested
        case .errorDatabaseInaccessible: return Self.deviceLocked
        case .errorAuthorizationDenied: return Self.notEntitled
        case .errorInvalidArgument: return Self.invalidRequest
        default: return Self.healthKit(code: error.errorCode)
        }
    }
}

/// One page of new and deleted samples. Store `anchor` on the device after the backend has accepted the page.
public struct HealthKitPage: Sendable {
    public let records: [NativeRecord]
    public let deletedRecordIDs: [String]
    /// Opaque continuation point. Pass it to the next call. Keep it on the device, one per type, window start and
    /// allowlist: with a different window or a wider allowlist it would silently skip older samples.
    public let anchor: Data
    /// Samples kept on the device because of who wrote them.
    public let excludedByOrigin: Int
    /// True when another page may follow.
    public let hasMore: Bool
}

/// Reads only requested types, read-only, and never uploads anything itself.
///
/// HealthKit hides read denials on purpose. A type without samples may be empty, denied or revoked, and this bridge
/// never claims to know which: all three simply mean "nothing to export".
public final class HealthKitBridge: Sendable {
    private let store = HKHealthStore()
    private let origins: OriginPolicy
    private let timeout: Duration

    public init(origins: OriginPolicy, timeout: Duration = .seconds(30)) {
        self.origins = origins
        self.timeout = timeout
    }

    public var deviceSupported: Bool { HKHealthStore.isHealthDataAvailable() }

    /// Shows the system permission sheet, for reading only. Returning normally does not mean access was granted.
    public func requestAuthorization(for types: [BridgeType]) async throws {
        guard deviceSupported else { throw HealthKitBridgeError.deviceUnsupported }
        do {
            try await store.requestAuthorization(toShare: [], read: Self.readTypes(types))
        } catch { throw HealthKitBridgeError.translate(error) }
    }

    /// `granted` means "the user has answered the permission request for this type", which is all HealthKit reveals.
    public func permissions(for types: [BridgeType]) async throws -> [PermissionGrant] {
        guard deviceSupported else { return types.map { PermissionGrant(native_type: $0.rawValue, granted: false) } }
        var grants: [PermissionGrant] = []
        for type in types {
            do {
                let status = try await store.statusForAuthorizationRequest(toShare: [], read: Self.readTypes([type]))
                grants.append(PermissionGrant(native_type: type.rawValue, granted: status == .unnecessary))
            } catch { throw HealthKitBridgeError.translate(error) }
        }
        return grants
    }

    /// The timeout cancels the query; it cannot return before HealthKit has reacted to that.
    ///
    /// Reads up to `limit` changes after `anchor` (nil starts from the beginning of the window).
    public func readPage(
        _ type: BridgeType, from start: Date, to end: Date, anchor: Data? = nil, limit: Int = 500
    ) async throws -> HealthKitPage {
        guard deviceSupported else { throw HealthKitBridgeError.deviceUnsupported }
        guard start < end, (1...NativeHandoffEnvelope.maxRecords).contains(limit) else {
            throw HealthKitBridgeError.invalidRequest
        }
        let previous = try anchor.map(Self.decode)
        let window = HKQuery.predicateForSamples(withStart: start, end: end)
        let descriptor = HKAnchoredObjectQueryDescriptor(
            predicates: [.sample(type: type.sampleType, predicate: window)], anchor: previous, limit: limit)
        let (store, origins) = (store, origins)
        // Map inside the task: the framework's result type is not Sendable, the finished page is.
        return try await Self.withTimeout(timeout) {
            let result = try await descriptor.result(for: store)
            var records: [NativeRecord] = []
            var excluded = 0
            for sample in result.addedSamples {
                let origin = OriginPolicy.normalized(sample.sourceRevision.source.bundleIdentifier)
                guard origins.decide(origin) == .allowed else {
                    excluded += 1
                    continue
                }
                if let record = HealthKitMapper.record(sample, as: type, origin: origin) { records.append(record) }
            }
            return HealthKitPage(
                records: records, deletedRecordIDs: result.deletedObjects.map(\.uuid.uuidString),
                anchor: try NSKeyedArchiver.archivedData(withRootObject: result.newAnchor, requiringSecureCoding: true),
                excludedByOrigin: excluded,
                hasMore: result.addedSamples.count + result.deletedObjects.count >= limit)
        }
    }

    static func readTypes(_ types: [BridgeType]) -> Set<HKObjectType> {
        types.reduce(into: []) { $0.formUnion($1.readTypes) }
    }

    static func decode(_ anchor: Data) throws -> HKQueryAnchor {
        guard let value = try? NSKeyedUnarchiver.unarchivedObject(ofClass: HKQueryAnchor.self, from: anchor) else {
            throw HealthKitBridgeError.invalidRequest
        }
        return value
    }

    static func withTimeout<T: Sendable>(
        _ limit: Duration, _ work: @escaping @Sendable () async throws -> T
    ) async throws -> T {
        do {
            return try await withThrowingTaskGroup(of: T.self) { group in
                group.addTask(operation: work)
                group.addTask {
                    try await Task.sleep(for: limit)
                    throw HealthKitBridgeError.timedOut
                }
                defer { group.cancelAll() }
                guard let first = try await group.next() else { throw CancellationError() }
                return first
            }
        } catch { throw HealthKitBridgeError.translate(error) }
    }
}
