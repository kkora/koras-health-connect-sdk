import CryptoKit
import XCTest
@testable import KorasHealthConnectBridge

final class HandoffSignerTests: XCTestCase {
    private let scope = HandoffScope(tenantID: "tenant-a", subjectID: "subject-1", consentGrantID: "native-grant")
    private let key = SymmetricKey(data: Data(repeating: 0x6b, count: 32))

    private func record(value: Double) -> NativeRecord {
        NativeRecord(native_type: "t", source_record_id: "1", start: "2026-05-31T08:00:00.000Z", value: value,
                     unit: "bpm", source_origin: "com.example")
    }

    /// Same vector as tests/unit/mobile/test_native_bridge_interop.py (HMAC-SHA256 of "{}" with 32 x "k").
    func testSignatureMatchesPythonVector() throws {
        XCTAssertEqual(try HandoffSigner.sign(Data("{}".utf8), key: key), "3ee8b232b00d38a65125697b8ca96902d432dd558eb14939ffda0723647e7f81")
    }

    func testShortKeyIsRefused() {
        XCTAssertThrowsError(try HandoffSigner.sign(Data(), key: SymmetricKey(size: .bits128))) {
            XCTAssertEqual($0 as? HandoffError, .keyTooShort)
        }
    }

    func testTimestampsAreISOStringsWithOffset() {
        let date = Date(timeIntervalSince1970: 1_780_207_200.25)
        XCTAssertEqual(HandoffTimestamp.string(date), "2026-05-31T06:00:00.250Z")
        XCTAssertEqual(HandoffTimestamp.string(date, timeZone: TimeZone(identifier: "Europe/Berlin")),
                       "2026-05-31T08:00:00.250+02:00")
    }

    func testEveryRequiredFieldIsEncoded() throws {
        let sealed = try HandoffSigner.seal(
            NativeHandoffEnvelope(scope: scope, permissions: [], records: [record(value: 60)]), key: key)
        let json = try XCTUnwrap(JSONSerialization.jsonObject(with: sealed.payload) as? [String: Any])
        XCTAssertEqual(json["handoff_version"] as? String, "1.1")
        XCTAssertEqual(json["platform"] as? String, "ios_healthkit")
        XCTAssertTrue(json["created_at"] is String)
        XCTAssertNotNil(json["envelope_id"])
        XCTAssertEqual(sealed.signature, try HandoffSigner.sign(sealed.payload, key: key))
    }

    func testEnvelopeIDsAreUnique() {
        let ids = (0..<100).map { _ in NativeHandoffEnvelope(scope: scope, permissions: [], records: []).envelope_id }
        XCTAssertEqual(Set(ids).count, 100)
    }

    func testNonFiniteValuesAndTooManyRecordsAreRefused() {
        XCTAssertThrowsError(try HandoffSigner.seal(
            NativeHandoffEnvelope(scope: scope, permissions: [], records: [record(value: .nan)]), key: key))
        let many = Array(repeating: record(value: 1), count: NativeHandoffEnvelope.maxRecords + 1)
        XCTAssertThrowsError(try HandoffSigner.seal(
            NativeHandoffEnvelope(scope: scope, permissions: [], records: many), key: key)) {
            XCTAssertEqual($0 as? HandoffError, .tooManyRecords)
        }
    }
}
