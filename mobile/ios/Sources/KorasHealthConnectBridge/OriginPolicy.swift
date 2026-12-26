import CryptoKit
import Foundation

/// Decides on the device which sources' records may leave it (ADR-015). The receiver enforces its own allowlist again;
/// filtering here keeps refused health data on the device.
public struct OriginPolicy: Sendable {
    public enum Decision: Equatable, Sendable { case allowed, policyHold, notAllowed, missing }

    /// Provider families on policy hold (HC-SDK-002, HC-SDK-007). Never admitted, whatever was selected.
    static let heldFamilies = ["strava", "oura"]

    /// What the receiver must allow to accept records from Apple devices.
    public static let appleDeviceOrigin = "com.apple.health.source"

    let sources: [HealthSource]

    /// `sources` are the ones the user chose and agreed to. An empty list allows nothing.
    public init(sources: some Sequence<HealthSource>) {
        self.sources = Set(sources).filter { HealthSource.kind(of: $0.identifier) == $0.kind }
            .sorted { $0.identifier < $1.identifier }
    }

    /// Compares the whole identifier exactly. Names and prefixes never count.
    func decide(_ identifier: String?) -> Decision {
        guard let identifier, !Self.fold(identifier).isEmpty else { return .missing }
        if Self.isHeld(identifier) { return .policyHold }
        return sources.contains { $0.identifier == identifier } ? .allowed : .notAllowed
    }

    /// The origin written into an envelope. An app keeps its bundle ID. An Apple device gets a label such as
    /// `com.apple.health.source-0123456789abcdef`: two devices stay apart, but the label reveals neither the device's
    /// identifier nor that two people or tenants share a device.
    static func handoffOrigin(_ source: HealthSource, for connection: HandoffScope) -> String {
        guard source.kind == .appleDevice else { return source.identifier }
        let digest = fingerprint([connection.tenantID, connection.subjectID, source.identifier])
        return "\(appleDeviceOrigin)-\(digest.prefix(16))"
    }

    /// One-way. Lengths keep "ab" + "c" apart from "a" + "bc".
    static func fingerprint(_ parts: [String]) -> String {
        let text = parts.map { "\($0.utf8.count):\($0)" }.joined()
        return SHA256.hash(data: Data(text.utf8)).map { String(format: "%02x", $0) }.joined()
    }

    static func isHeld(_ origin: String) -> Bool {
        let parts = fold(origin).unicodeScalars
            .split { !("a"..."z").contains($0) && !("0"..."9").contains($0) }.map { String($0) }
        let joined = parts.joined()
        return joined.contains("strava") || (parts + [joined]).contains { part in heldFamilies.contains { part.hasPrefix($0) } }
    }

    /// Plain ASCII identifiers only, so look-alike letters and invisible characters are never allowed.
    static func isValid(_ origin: String) -> Bool {
        origin.range(of: "\\A[A-Za-z0-9][A-Za-z0-9._-]*\\z", options: .regularExpression) != nil
    }

    private static func fold(_ value: String) -> String {
        value.precomposedStringWithCompatibilityMapping.lowercased().trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
