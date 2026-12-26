import CryptoKit
import Foundation

/// Mirrors schemas/v1/native-handoff.schema.json (handoff_version "1.1").
///
/// Timestamps are strings, not `Date`: `JSONEncoder` would otherwise write seconds since 2001, and a `Date` cannot
/// carry the UTC offset the sample was recorded with. Build them with `HandoffTimestamp`.
public struct PermissionGrant: Codable, Equatable, Sendable {
    public let native_type: String
    public let granted: Bool

    public init(native_type: String, granted: Bool) {
        self.native_type = native_type
        self.granted = granted
    }
}

public struct NativeRecord: Codable, Equatable, Sendable {
    public let native_type: String
    public let source_record_id: String
    public var source_version: String?
    public let start: String
    public var end: String?
    public var value: Double?
    public var unit: String?
    public var duration_seconds: Double?
    /// Bundle ID of the app that wrote the record, or a label for an Apple device (`OriginPolicy.handoffOrigin`).
    /// The receiver refuses records without one.
    public let source_origin: String

    public init(
        native_type: String, source_record_id: String, source_version: String? = nil, start: String,
        end: String? = nil, value: Double? = nil, unit: String? = nil, duration_seconds: Double? = nil,
        source_origin: String
    ) {
        self.native_type = native_type
        self.source_record_id = source_record_id
        self.source_version = source_version
        self.start = start
        self.end = end
        self.value = value
        self.unit = unit
        self.duration_seconds = duration_seconds
        self.source_origin = source_origin
    }
}

/// Who the envelope is for. Issued by the consumer backend together with the handoff key.
public struct HandoffScope: Equatable, Sendable {
    public let tenantID: String
    public let subjectID: String
    public let consentGrantID: String

    public init(tenantID: String, subjectID: String, consentGrantID: String) {
        self.tenantID = tenantID
        self.subjectID = subjectID
        self.consentGrantID = consentGrantID
    }
}

public struct NativeHandoffEnvelope: Codable, Equatable, Sendable {
    public static let handoffVersion = "1.1"
    public static let bridgeVersion = "0.3.0"
    public static let maxRecords = 10_000

    public let handoff_version: String
    /// Unique per envelope: the receiver rejects replays.
    public let envelope_id: String
    public let platform: String
    public let tenant_id: String
    public let subject_id: String
    public let consent_grant_id: String
    public let created_at: String
    public let device_supported: Bool
    public let bridge_version: String
    public let permissions: [PermissionGrant]
    public let records: [NativeRecord]
    public let deleted_record_ids: [String]
    public let change_token_expired: Bool
    public let next_page_token: String?

    public init(
        scope: HandoffScope, permissions: [PermissionGrant], records: [NativeRecord], deletedRecordIDs: [String] = [],
        deviceSupported: Bool = true, resyncRequired: Bool = false, nextPageToken: String? = nil,
        createdAt: Date = Date(), envelopeID: String = UUID().uuidString
    ) {
        handoff_version = Self.handoffVersion
        envelope_id = envelopeID
        platform = "ios_healthkit"
        tenant_id = scope.tenantID
        subject_id = scope.subjectID
        consent_grant_id = scope.consentGrantID
        created_at = HandoffTimestamp.string(createdAt)
        device_supported = deviceSupported
        bridge_version = Self.bridgeVersion
        self.permissions = permissions
        self.records = records
        deleted_record_ids = deletedRecordIDs
        change_token_expired = resyncRequired
        next_page_token = nextPageToken
    }
}

public enum HandoffTimestamp {
    /// ISO 8601 with milliseconds and an explicit offset ("Z" when no source time zone is known).
    public static func string(_ date: Date, timeZone: TimeZone? = nil) -> String {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        formatter.timeZone = timeZone ?? TimeZone(secondsFromGMT: 0)
        return formatter.string(from: date)
    }
}

public enum HandoffError: Error, Equatable {
    case keyTooShort
    case tooManyRecords
    case payloadTooLarge
}

/// The exact bytes to send plus their signature. Send `payload` unchanged: re-encoding breaks the signature.
public struct SignedHandoff: Equatable, Sendable {
    public let payload: Data
    public let signature: String
}

public enum HandoffSigner {
    public static let maxPayloadBytes = 8 * 1024 * 1024

    /// HMAC-SHA256 over the exact JSON bytes sent to the consumer backend (lower-case hex).
    public static func sign(_ payload: Data, key: SymmetricKey) throws -> String {
        guard key.bitCount >= 256 else { throw HandoffError.keyTooShort }
        return HMAC<SHA256>.authenticationCode(for: payload, using: key).map { String(format: "%02x", $0) }.joined()
    }

    public static func seal(_ envelope: NativeHandoffEnvelope, key: SymmetricKey) throws -> SignedHandoff {
        guard envelope.records.count <= NativeHandoffEnvelope.maxRecords,
              envelope.deleted_record_ids.count <= NativeHandoffEnvelope.maxRecords
        else { throw HandoffError.tooManyRecords }
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        let payload = try encoder.encode(envelope)  // throws on NaN and infinity
        guard payload.count <= maxPayloadBytes else { throw HandoffError.payloadTooLarge }
        return SignedHandoff(payload: payload, signature: try sign(payload, key: key))
    }
}
