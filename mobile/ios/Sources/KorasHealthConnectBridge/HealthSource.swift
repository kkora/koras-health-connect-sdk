import Foundation
import HealthKit

/// Something that wrote samples to HealthKit. Only `HealthKitBridge.discoverSources` and `decode` create one, so a source
/// can never be guessed from a name or a bundle-ID prefix.
///
/// Apple names its devices `com.apple.health.<UUID>`. That identifier is private to the device: it is used for exact
/// matching here and never appears in a description, a log or an envelope (see `OriginPolicy.handoffOrigin`).
public struct HealthSource: Sendable {
    public enum Kind: Sendable, Equatable {
        /// An iPhone, Apple Watch or other Apple device that recorded the samples itself. HealthKit does not say which:
        /// show `name` and let the user decide.
        case appleDevice
        /// Values typed into Apple's Health app.
        case healthApp
        /// Any other app, identified by its bundle ID.
        case app
    }

    public let kind: Kind
    /// Only for showing the user a choice. It can contain a person's name and anyone can change it, so never use it to
    /// decide anything, and never store or send it.
    public let name: String
    let identifier: String
    /// Nil only in tests. Queries refuse a source without it.
    let source: HKSource?

    init(kind: Kind, name: String, identifier: String, source: HKSource? = nil) {
        self.kind = kind
        self.name = name
        self.identifier = identifier
        self.source = source
    }

    /// Nil for policy-held apps and for identifiers that do not name one Apple device or one app exactly.
    init?(_ source: HKSource) {
        guard let kind = Self.kind(of: source.bundleIdentifier) else { return nil }
        self.init(kind: kind, name: source.name, identifier: source.bundleIdentifier, source: source)
    }

    /// The bundle ID of an app. Nil for Apple devices, whose identifier must not be shown.
    public var bundleID: String? { kind == .appleDevice ? nil : identifier }

    /// Keeps a choice for the next launch. Store it privately on the device and leave it out of backups.
    public func encode() throws -> Data {
        guard let source else { throw HealthKitBridgeError.unexpected }
        return try NSKeyedArchiver.archivedData(withRootObject: source, requiringSecureCoding: true)
    }

    /// Nil if the data is damaged or names a source that may not be used.
    public static func decode(_ data: Data) -> HealthSource? {
        (try? NSKeyedUnarchiver.unarchivedObject(ofClass: HKSource.self, from: data)).flatMap(HealthSource.init)
    }

    static func kind(of identifier: String) -> Kind? {
        if OriginPolicy.isHeld(identifier) || !OriginPolicy.isValid(identifier) { return nil }
        if identifier == "com.apple.Health" { return .healthApp }
        if matches(identifier, "com\\.apple\\.health\\.\(uuid)") { return .appleDevice }
        // Neither an app nor an Apple device: a look-alike, or a Bluetooth sensor, which is named by a bare UUID.
        let folded = identifier.lowercased()
        if folded == "com.apple.health" || folded.hasPrefix("com.apple.health.") || matches(identifier, uuid) { return nil }
        return .app
    }

    private static let uuid = "[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}"

    private static func matches(_ text: String, _ pattern: String) -> Bool {
        text.range(of: "\\A(?:\(pattern))\\z", options: .regularExpression) != nil
    }
}

extension HealthSource: Hashable {
    public static func == (left: Self, right: Self) -> Bool { left.identifier == right.identifier }
    public func hash(into hasher: inout Hasher) { hasher.combine(identifier) }
}

extension HealthSource: CustomStringConvertible, CustomDebugStringConvertible, CustomReflectable {
    public var description: String { "HealthSource(\(kind))" }
    public var debugDescription: String { description }
    public var customMirror: Mirror { Mirror(self, children: ["kind": kind]) }
}

/// What HealthKit lists for the requested types.
public struct SourceDiscovery: Sendable {
    /// Sources the user may choose from. Empty can mean no data or no read access: HealthKit does not say which.
    public let sources: [HealthSource]
    /// Sources that cannot be chosen: on policy hold, or not identifiable as one app or Apple device.
    public let withheld: Int
}
