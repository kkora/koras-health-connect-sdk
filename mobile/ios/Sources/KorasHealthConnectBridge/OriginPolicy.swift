import Foundation

/// Decides on the device which writing apps' records may leave it (ADR-015). The receiver enforces the same rule
/// again; filtering here keeps refused health data on the device.
public struct OriginPolicy: Sendable {
    public enum Decision: Equatable, Sendable { case allowed, policyHold, notAllowed, missing }

    /// Provider families on policy hold (HC-SDK-002, HC-SDK-007). Never admitted, whatever the allowlist says.
    static let heldFamilies = ["strava", "oura"]

    private let allowed: Set<String>

    public init(allowedOrigins: some Sequence<String>) {
        allowed = Set(allowedOrigins.map(Self.fold).filter(Self.isValid))
    }

    /// Apple's own per-device sources are named `com.apple.health.<device UUID>`. The UUID identifies a device, so
    /// it is removed before anything leaves the phone.
    public static func normalized(_ bundleIdentifier: String) -> String {
        let trimmed = bundleIdentifier.trimmingCharacters(in: .whitespacesAndNewlines)
        return fold(trimmed).hasPrefix("com.apple.health.") ? "com.apple.health" : trimmed
    }

    public func decide(_ origin: String?) -> Decision {
        guard let origin, !Self.fold(origin).isEmpty else { return .missing }
        if Self.isHeld(origin) { return .policyHold }
        return Self.isValid(origin) && allowed.contains(Self.fold(origin)) ? .allowed : .notAllowed
    }

    static func isHeld(_ origin: String) -> Bool {
        let parts = fold(origin).unicodeScalars
            .split { !("a"..."z").contains($0) && !("0"..."9").contains($0) }.map { String($0) }
        let joined = parts.joined()
        return joined.contains("strava") || (parts + [joined]).contains { part in heldFamilies.contains { part.hasPrefix($0) } }
    }

    /// Plain ASCII identifiers only, so look-alike letters and invisible characters are never allowed.
    private static func isValid(_ origin: String) -> Bool {
        origin.range(of: "^[A-Za-z0-9][A-Za-z0-9._-]*\\z", options: .regularExpression) != nil
    }

    private static func fold(_ value: String) -> String {
        value.precomposedStringWithCompatibilityMapping.lowercased().trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
