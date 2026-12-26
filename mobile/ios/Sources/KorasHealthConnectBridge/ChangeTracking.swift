import Foundation

/// Where change tracking stands for one connection: per type a HealthKit anchor, the window, and the IDs of the records
/// already handed over. HealthKit reports a deletion as a bare ID, without the source. The IDs are the only way to tell
/// the deletion of a delivered record from one in another app's data.
///
/// Values never change; each step returns a new one. Around each delivery, store two of them:
/// 1. before sending a page, `remember(type, page)`: the old position plus the new IDs;
/// 2. after the backend accepted it, the `tracking` of that page.
///
/// A failed delivery is then repeated, and a record whose delivery was not confirmed is still known when it is deleted.
/// Use one value at a time: pass the result of one call to the next. Calls for two types that start from the same value
/// would each lose what the other one noted. To reset tracking, drop the value and any stored copy.
///
/// The anchors and record IDs belong to the user's device. Never send or log them, and leave a stored copy out of backups:
/// an anchor means nothing on another device.
public struct ChangeTracking: Sendable, Equatable {
    struct TypeState: Codable, Equatable, Sendable {
        /// False once tracking ended. The IDs are kept, because the backend still has those records.
        var active = true
        var start: Date
        var end: Date?
        /// Nil until the first page was read.
        var anchor: Data?
        /// The date from which the user allowed reading, if limited.
        var readableFrom: Date?
        /// When these sources were last seen to be readable, at first the time of the start.
        var upToDateAt: Date?
        var delivered: Set<String> = []
    }

    private struct State: Codable, Equatable, Sendable {
        var version = ChangeTracking.version
        var selection: String
        var types: [String: TypeState] = [:]
    }

    private static let version = 1
    private var state: State

    init(selection: String) { state = State(selection: selection) }

    /// Types being tracked.
    public var types: [BridgeType] { BridgeType.allCases.filter { active($0) != nil } }

    /// Adds the records of a page you are about to deliver, so that their deletion is reported later.
    public func remember(_ type: BridgeType, _ page: HealthKitPage) -> ChangeTracking {
        guard var next = active(type) else { return self }
        next.delivered.formUnion(page.records.map(\.source_record_id))
        return with(type, next)
    }

    /// For app-private storage.
    public func encode() throws -> Data { try JSONEncoder().encode(state) }

    /// Nil if the data is damaged or from another version. Start tracking again in that case.
    public static func decode(_ data: Data) -> ChangeTracking? {
        guard let state = try? JSONDecoder().decode(State.self, from: data), state.version == version else { return nil }
        var tracking = ChangeTracking(selection: state.selection)
        tracking.state = state
        return tracking
    }

    static func selection(_ connection: HandoffScope, _ origins: OriginPolicy) -> String {
        OriginPolicy.fingerprint(
            [connection.tenantID, connection.subjectID, connection.consentGrantID] + origins.sources.map(\.identifier))
    }

    func matches(_ selection: String) -> Bool { state.selection == selection }

    func active(_ type: BridgeType) -> TypeState? { state.types[type.rawValue].flatMap { $0.active ? $0 : nil } }

    /// Starts from the beginning of the window. Earlier deliveries stay known.
    func begin(_ type: BridgeType, from start: Date, to end: Date?, at time: Date) -> ChangeTracking {
        with(type, TypeState(start: start, end: end, upToDateAt: time, delivered: state.types[type.rawValue]?.delivered ?? []))
    }

    /// Ends tracking of one type, for example because the user no longer shares it. The IDs of delivered records stay.
    public func stop(_ type: BridgeType) -> ChangeTracking {
        guard var next = state.types[type.rawValue] else { return self }
        (next.active, next.anchor, next.readableFrom, next.upToDateAt) = (false, nil, nil, nil)
        return with(type, next)
    }

    func with(_ type: BridgeType, _ value: TypeState) -> ChangeTracking {
        var copy = self
        copy.state.types[type.rawValue] = value
        return copy
    }
}

/// Leaves out anchors and IDs, so that logging a value cannot reveal them.
extension ChangeTracking: CustomStringConvertible, CustomDebugStringConvertible, CustomReflectable {
    public var description: String { "ChangeTracking(\(types.map(\.rawValue)))" }
    public var debugDescription: String { description }
    public var customMirror: Mirror { Mirror(self, children: ["types": types]) }
}

/// One page of changes of one type. Deliver `page`, then keep `tracking` in place of the old value; `ChangeTracking` says
/// what to store before that. If `hasMore`, call again with `tracking`.
public struct TrackedChanges: Sendable {
    public let page: HealthKitPage
    public let tracking: ChangeTracking
    public var hasMore = false
}
