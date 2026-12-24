import CryptoKit
import Foundation

/// Mirrors schemas/v1/native-handoff.schema.json (handoff_version "1.0").
public struct PermissionGrant: Codable, Equatable {
    public let native_type: String
    public let granted: Bool
}

public struct NativeRecord: Codable, Equatable {
    public let native_type: String
    public let source_record_id: String
    public let source_version: String?
    public let start: Date
    public let end: Date?
    public let value: Double?
    public let unit: String?
    public let duration_seconds: Double?
}

public struct NativeHandoffEnvelope: Codable {
    public var handoff_version = "1.0"
    /// Unique per envelope (the receiver rejects replays); e.g. UUID().uuidString.
    public var envelope_id = UUID().uuidString
    public let platform = "ios_healthkit"
    public let tenant_id: String
    public let subject_id: String
    public let consent_grant_id: String
    public let created_at: Date
    public let device_supported: Bool
    public let bridge_version: String
    public let permissions: [PermissionGrant]
    public let records: [NativeRecord]
    public var deleted_record_ids: [String] = []
    public var change_token_expired = false
    public var next_page_token: String?
}

public enum HandoffSigner {
    /// HMAC-SHA256 over the exact JSON bytes sent to the consumer backend (hex). Key provisioned by the backend.
    public static func sign(_ payload: Data, key: SymmetricKey) -> String {
        HMAC<SHA256>.authenticationCode(for: payload, using: key).map { String(format: "%02x", $0) }.joined()
    }
}
