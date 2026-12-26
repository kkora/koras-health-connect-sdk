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
    /// The page token does not belong to this read. Change tracking reports a bad anchor as `ReadStatus.trackingEnded`.
    case invalidAnchor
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

/// Says why a page is empty. HealthKit hides read denials on purpose, so no value ever means "denied".
public enum ReadStatus: Equatable, Sendable {
    /// HealthKit was asked. No records can mean there are none, or that reading is not allowed.
    case read
    /// No source was selected, so HealthKit was not asked for samples.
    case noSourceSelected
    /// HealthKit lists none of the selected sources for this type, so it was not asked for samples. The source may have no
    /// data of this type, or reading may not be allowed. On a later page of a read: what was read so far may be incomplete.
    case sourceNotFound
    /// Change tracking was never started for this type, or it ended.
    case notTracked
    /// The selected sources, the user or the consent grant are not those that change tracking was started with.
    case selectionChanged
    /// The anchor is unusable, the user now shares older history than before, or for 30 days nothing showed that the
    /// sources can still be read, so that HealthKit may have dropped deletions.
    case trackingEnded
}

/// One page of samples from the selected sources.
public struct HealthKitPage: Equatable, Sendable {
    public var records: [NativeRecord] = []
    /// Only records that were handed over before. Always empty for a plain read.
    public var deletedRecordIDs: [String] = []
    /// Continues a plain read of the same type, window and sources.
    public var nextPageToken: Data?
    /// Samples the bridge refused: values typed in by hand under a device's name, or, against expectation, samples of a
    /// source that was not selected.
    public var excludedByOrigin = 0
    /// Set if the user shares only recent history and the window starts earlier: nothing before this date was read, and
    /// records may exist there. Known from iOS 27 on; older versions do not have this choice.
    public var readableFrom: Date?
    /// Changes were missed. Start tracking again and send the window again. Do not treat records that are missing then as
    /// deleted: they are also missing when reading is no longer allowed.
    public var resyncRequired = false
    public var status = ReadStatus.read
}

/// Reads only requested types from selected sources, read-only, and never uploads anything itself.
///
/// HealthKit hides read denials on purpose. A type without samples may be empty, denied or revoked, and this bridge
/// never claims to know which: all three simply mean "nothing to export".
public final class HealthKitBridge: Sendable {
    /// Our own limit. Apple gives none, but says that notices of deleted samples may be removed at any time.
    static let maxTrackingAge: TimeInterval = 30 * 86_400
    static let clockTolerance: TimeInterval = 86_400

    private let authorizer = HKHealthStore()
    private let store: any HealthStoreReading
    private let connection: HandoffScope
    private let origins: OriginPolicy
    private let timeout: Duration
    private let now: @Sendable () -> Date

    /// `connection` is who the data is for. Records, labels and change tracking are bound to it.
    public convenience init(connection: HandoffScope, origins: OriginPolicy, timeout: Duration = .seconds(30)) {
        self.init(connection: connection, origins: origins, timeout: timeout, store: nil)
    }

    init(
        connection: HandoffScope, origins: OriginPolicy, timeout: Duration = .seconds(30),
        store: (any HealthStoreReading)?, now: @escaping @Sendable () -> Date = { Date() }
    ) {
        self.connection = connection
        self.origins = origins
        self.timeout = timeout
        self.store = store ?? LiveHealthStore(store: authorizer)
        self.now = now
    }

    public var deviceSupported: Bool { store.isAvailable }

    /// Shows the system permission sheet, for reading only. Returning normally does not mean access was granted.
    public func requestAuthorization(for types: [BridgeType]) async throws {
        guard deviceSupported else { throw HealthKitBridgeError.deviceUnsupported }
        do {
            try await authorizer.requestAuthorization(toShare: [], read: Self.readTypes(types))
        } catch { throw HealthKitBridgeError.translate(error) }
    }

    /// `granted` means "the user has answered the permission request for this type", which is all HealthKit reveals.
    public func permissions(for types: [BridgeType]) async throws -> [PermissionGrant] {
        guard deviceSupported else { return types.map { PermissionGrant(native_type: $0.rawValue, granted: false) } }
        var grants: [PermissionGrant] = []
        for type in types {
            do {
                let status = try await authorizer.statusForAuthorizationRequest(toShare: [], read: Self.readTypes([type]))
                grants.append(PermissionGrant(native_type: type.rawValue, granted: status == .unnecessary))
            } catch { throw HealthKitBridgeError.translate(error) }
        }
        return grants
    }

    /// Lists who wrote samples of `types`, so that the user can choose. Reads no samples. Request access first: HealthKit
    /// lists only what the app may read. Policy-held apps are counted in `withheld` and never offered.
    public func discoverSources(for types: [BridgeType]) async throws -> SourceDiscovery {
        guard deviceSupported else { throw HealthKitBridgeError.deviceUnsupported }
        guard !types.isEmpty else { throw HealthKitBridgeError.invalidRequest }
        let store = store
        return try await Self.withTimeout(timeout) {
            var (found, withheld): (Set<HealthSource>, Set<String>) = ([], [])
            for type in types {
                let part = try await store.sources(of: type)
                found.formUnion(part.usable)
                withheld.formUnion(part.withheld)
            }
            return SourceDiscovery(
                sources: found.sorted { ($0.name, $0.identifier) < ($1.name, $1.identifier) },
                withheld: withheld.count)
        }
    }

    /// Reads one page of a bounded window. HealthKit is asked only for the selected sources, and not at all if none is
    /// selected or known for this type. To learn about later changes and deletions, use `changes`.
    ///
    /// The timeout cancels the query; it cannot return before HealthKit has reacted to that.
    public func readPage(
        _ type: BridgeType, from start: Date, to end: Date, pageToken: Data? = nil, limit: Int = 500
    ) async throws -> HealthKitPage {
        guard deviceSupported else { throw HealthKitBridgeError.deviceUnsupported }
        guard start < end, (1...NativeHandoffEnvelope.maxRecords).contains(limit) else {
            throw HealthKitBridgeError.invalidRequest
        }
        guard !origins.sources.isEmpty else { return HealthKitPage(status: .noSourceSelected) }
        // A page token used with another window or selection would silently skip samples.
        let read = OriginPolicy.fingerprint([
            type.rawValue, "\(start.timeIntervalSince1970)", "\(end.timeIntervalSince1970)",
            ChangeTracking.selection(connection, origins),
        ])
        let previous = try pageToken.map { try PageToken.decode($0, for: read) }
        let (store, selected) = (store, origins.sources)
        let (result, limited): (StoreChanges?, Date?) = try await Self.withTimeout(timeout) {
            let limited = try await store.historyLimit(of: type)
            func known() async throws -> [HealthSource] {
                let listed = try await store.sources(of: type).usable
                return selected.filter(listed.contains)
            }
            let sources = previous == nil ? try await known() : selected
            if sources.isEmpty { return (nil, limited) }
            let result = try await store.changes(
                of: type, from: sources, start: start, end: end, anchor: previous, limit: limit)
            // An empty later page is also what HealthKit returns when reading was switched off in between.
            if previous != nil, result.added.isEmpty, try await known().isEmpty { return (nil, limited) }
            return (result, limited)
        }
        let readableFrom = limited.flatMap { $0 > start ? $0 : nil }
        guard let result else { return HealthKitPage(readableFrom: readableFrom, status: .sourceNotFound) }
        var page = page(result, type)
        page.readableFrom = readableFrom
        if Self.isFull(result, limit) { page.nextPageToken = try PageToken(anchor: result.anchor, read: read).encode() }
        return page
    }

    /// Starts change tracking. The first pages of `changes` then deliver the window from `start`, and later ones what
    /// changed in it since. Nothing is read here.
    ///
    /// If `previous` belongs to the same connection and sources, its types that are not in `types` continue, and the IDs of
    /// records delivered earlier are kept, so that their deletion is still reported. Pass it when you have it.
    public func startTracking(
        _ types: [BridgeType], from start: Date, to end: Date? = nil, previous: ChangeTracking? = nil
    ) throws -> ChangeTracking {
        guard end.map({ start < $0 }) ?? true else { throw HealthKitBridgeError.invalidRequest }
        let selection = ChangeTracking.selection(connection, origins)
        let base = previous.flatMap { $0.matches(selection) ? $0 : nil } ?? ChangeTracking(selection: selection)
        if origins.sources.isEmpty { return base }
        let time = now()
        return types.reduce(base) { $0.begin($1, from: start, to: end, at: time) }
    }

    /// Reads one page of changes of one type. Deletions are reported only for records that were handed over before.
    ///
    /// Errors, a locked device and cancellation leave `tracking` as it was: call again with the same value. While reading
    /// is switched off, HealthKit answers as if nothing had changed. The bridge then keeps its position, so that samples
    /// written meanwhile arrive once reading is allowed again.
    public func changes(_ type: BridgeType, _ tracking: ChangeTracking, limit: Int = 500) async throws -> TrackedChanges {
        guard deviceSupported else { throw HealthKitBridgeError.deviceUnsupported }
        guard (1...NativeHandoffEnvelope.maxRecords).contains(limit) else { throw HealthKitBridgeError.invalidRequest }
        func ended(_ status: ReadStatus, _ next: ChangeTracking) -> TrackedChanges {
            TrackedChanges(page: HealthKitPage(resyncRequired: true, status: status), tracking: next)
        }
        if origins.sources.isEmpty {
            return TrackedChanges(page: HealthKitPage(status: .noSourceSelected), tracking: tracking)
        }
        guard tracking.matches(ChangeTracking.selection(connection, origins)) else {
            return ended(.selectionChanged, tracking)
        }
        guard var state = tracking.active(type) else { return ended(.notTracked, tracking) }
        let time = now()
        guard let last = state.upToDateAt,
              (-Self.clockTolerance...Self.maxTrackingAge).contains(time.timeIntervalSince(last))
        else { return ended(.trackingEnded, tracking.stop(type)) }

        let answer: Answer
        do {
            answer = try await ask(type, state, limit)
        } catch HealthKitBridgeError.invalidAnchor {
            return ended(.trackingEnded, tracking.stop(type))
        } catch HealthKitBridgeError.invalidRequest where state.anchor != nil {
            // Everything else in the request is known to be valid, so HealthKit refuses the anchor.
            return ended(.trackingEnded, tracking.stop(type))
        }
        let result: StoreChanges, readable: Bool, limited: Date?
        switch answer {
        case .notListed: return TrackedChanges(page: HealthKitPage(status: .sourceNotFound), tracking: tracking)
        case .historyWidened: return ended(.trackingEnded, tracking.stop(type))
        case let .changes(changes, isReadable, from): (result, readable, limited) = (changes, isReadable, from)
        }

        var page = page(result, type)
        page.readableFrom = limited
        page.deletedRecordIDs = Self.deletions(result, state).sorted()
        let hasMore = Self.isFull(result, limit)
        if readable || (hasMore && !result.added.isEmpty) {
            (state.anchor, state.readableFrom) = (result.anchor, limited)
            if readable { state.upToDateAt = time }
        }
        state.delivered.formUnion(page.records.map(\.source_record_id))
        state.delivered.subtract(page.deletedRecordIDs)
        return TrackedChanges(page: page, tracking: tracking.with(type, state), hasMore: hasMore)
    }

    private enum Answer: Sendable {
        case notListed
        case historyWidened
        /// `readable`: seen to be readable now. False proves nothing. `limited`: start of the shared history, if later than
        /// the start of the window.
        case changes(StoreChanges, readable: Bool, limited: Date?)
    }

    private func ask(_ type: BridgeType, _ state: ChangeTracking.TypeState, _ limit: Int) async throws -> Answer {
        let (store, sources) = (store, origins.sources)
        return try await Self.withTimeout(timeout) {
            // Not later: a source is no longer listed once its last sample was deleted, and that deletion must arrive.
            if state.anchor == nil, state.delivered.isEmpty {
                let listed = try await store.sources(of: type).usable
                if !sources.contains(where: listed.contains) { return .notListed }
            }
            let limited = try await store.historyLimit(of: type).flatMap { $0 > state.start ? $0 : nil }
            // The anchor is already past the older samples that can be read now.
            if state.anchor != nil, let before = state.readableFrom, limited.map({ $0 < before }) ?? true {
                return .historyWidened
            }
            var result: StoreChanges, anchor = state.anchor
            repeat {  // skips pages that hold nothing but deletions of other apps
                result = try await store.changes(
                    of: type, from: sources, start: state.start, end: state.end, anchor: anchor, limit: limit)
                anchor = result.anchor
            } while Self.isFull(result, limit) && result.added.isEmpty && Self.deletions(result, state).isEmpty

            // The app can always read its own samples, and deletions may arrive without permission. Only a sample of another
            // source shows that reading is allowed.
            let own = store.ownIdentifier
            let others = sources.filter { $0.identifier != own }
            var readable = others.isEmpty
                || result.added.contains { sample in others.contains { $0.identifier == sample.origin } }
            if !readable {
                readable = try await store.hasSamples(of: type, from: others, start: state.start, end: state.end)
            }
            return .changes(result, readable: readable, limited: limited)
        }
    }

    /// Deletions of delivered records. A record that is also in the answer exists again.
    private static func deletions(_ result: StoreChanges, _ state: ChangeTracking.TypeState) -> Set<String> {
        Set(result.deleted.map(\.uuidString)).intersection(state.delivered)
            .subtracting(result.added.map(\.sample.uuid.uuidString))
    }

    /// Checks every sample's source again and converts what passes.
    private func page(_ result: StoreChanges, _ type: BridgeType) -> HealthKitPage {
        var page = HealthKitPage()
        for stored in result.added {
            guard origins.decide(stored.origin) == .allowed,
                  let source = origins.sources.first(where: { $0.identifier == stored.origin }),
                  // Typed-in values belong to the Health app and must not pass for a device's own measurement.
                  !(source.kind == .appleDevice && stored.sample.metadata?[HKMetadataKeyWasUserEntered] as? Bool == true)
            else {
                page.excludedByOrigin += 1
                continue
            }
            let origin = OriginPolicy.handoffOrigin(source, for: connection)
            if let record = HealthKitMapper.record(stored.sample, as: type, origin: origin) { page.records.append(record) }
        }
        return page
    }

    private static func isFull(_ result: StoreChanges, _ limit: Int) -> Bool {
        result.added.count + result.deleted.count >= limit
    }

    static func readTypes(_ types: [BridgeType]) -> Set<HKObjectType> {
        types.reduce(into: []) { $0.formUnion($1.readTypes) }
    }

    /// Ties a HealthKit anchor to the read it came from.
    private struct PageToken: Codable {
        let anchor: Data
        let read: String

        func encode() throws -> Data { try JSONEncoder().encode(self) }

        static func decode(_ data: Data, for read: String) throws -> Data {
            guard let token = try? JSONDecoder().decode(PageToken.self, from: data), token.read == read else {
                throw HealthKitBridgeError.invalidAnchor
            }
            return token.anchor
        }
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
        } catch {
            if Task.isCancelled { throw CancellationError() }  // HealthKit may report it as an error of its own
            throw HealthKitBridgeError.translate(error)
        }
    }
}
