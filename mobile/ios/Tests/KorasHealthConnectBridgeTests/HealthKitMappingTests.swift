import CryptoKit
import HealthKit
import XCTest
@testable import KorasHealthConnectBridge

/// All samples are synthetic and built in memory. Nothing is read from or written to a health store.
final class HealthKitMappingTests: XCTestCase {
    static let origin = "com.example.synthetic.tracker"
    private let start = Date(timeIntervalSince1970: 1_780_207_200)  // 2026-05-31T06:00:00Z
    private let berlin = [HKMetadataKeyTimeZone: "Europe/Berlin"]

    private func quantity(_ type: BridgeType, _ value: Double, unit: HKUnit, seconds: TimeInterval = 0) -> HKQuantitySample {
        HKQuantitySample(type: type.sampleType as! HKQuantityType, quantity: HKQuantity(unit: unit, doubleValue: value),
                         start: start, end: start.addingTimeInterval(seconds), metadata: berlin)
    }

    private func run(_ activity: HKWorkoutActivityType = .running) -> HKWorkout {
        HKWorkout(activityType: activity, start: start, end: start.addingTimeInterval(1800), workoutEvents: nil,
                  totalEnergyBurned: nil, totalDistance: HKQuantity(unit: .meter(), doubleValue: 5000), metadata: berlin)
    }

    private func samples() -> [(BridgeType, HKSample)] {
        let bpm = HKUnit.count().unitDivided(by: .minute())
        return [
            (.heartRate, quantity(.heartRate, 62, unit: bpm)),
            (.restingHeartRate, quantity(.restingHeartRate, 51, unit: bpm, seconds: 86_400)),
            (.stepCount, quantity(.stepCount, 8200, unit: .count(), seconds: 3600)),
            (.oxygenSaturation, quantity(.oxygenSaturation, 0.97, unit: .percent())),
            (.heartRateVariability, quantity(.heartRateVariability, 0.0485, unit: .second())),
            (.vo2Max, quantity(.vo2Max, 47.5, unit: HKUnit(from: "ml/kg*min"))),
            (.activeEnergy, quantity(.activeEnergy, 878.64, unit: .jouleUnit(with: .kilo), seconds: 3600)),
            (.runningWorkout, run()),
        ]
    }

    private func records() throws -> [NativeRecord] {
        try samples().map { type, sample in
            try XCTUnwrap(HealthKitMapper.record(sample, as: type, origin: Self.origin), type.rawValue)
        }
    }

    func testValuesAreConvertedToContractUnits() throws {
        let byType = Dictionary(uniqueKeysWithValues: try records().map { ($0.native_type, $0) })
        let expected: [(BridgeType, Double, String)] = [
            (.heartRate, 62, "bpm"), (.restingHeartRate, 51, "bpm"), (.stepCount, 8200, "count"),
            (.oxygenSaturation, 97, "%"), (.heartRateVariability, 48.5, "hrv_ms"), (.vo2Max, 47.5, "mL/kg/min"),
            (.activeEnergy, 210, "kcal"),
        ]
        for (type, value, unit) in expected {
            let record = try XCTUnwrap(byType[type.rawValue])
            XCTAssertEqual(try XCTUnwrap(record.value), value, accuracy: 0.001, type.rawValue)
            XCTAssertEqual(record.unit, unit)
        }
    }

    func testSourceTimeZoneIsKeptAndPointSamplesHaveNoEnd() throws {
        let all = try records()
        XCTAssertTrue(all.allSatisfy { $0.start == "2026-05-31T08:00:00.000+02:00" })
        XCTAssertNil(all[0].end)
        XCTAssertEqual(all[2].end, "2026-05-31T09:00:00.000+02:00")
        let noZone = HKQuantitySample(type: HKQuantityType(.stepCount), quantity: HKQuantity(unit: .count(), doubleValue: 1),
                                      start: start, end: start)
        XCTAssertEqual(HealthKitMapper.record(noZone, as: .stepCount, origin: "x")?.start, "2026-05-31T06:00:00.000Z")
    }

    func testOnlyRunningWorkoutsMapAndTypesMustMatch() throws {
        XCTAssertNil(HealthKitMapper.record(run(.cycling), as: .runningWorkout, origin: Self.origin))
        XCTAssertNil(HealthKitMapper.record(samples()[0].1, as: .stepCount, origin: Self.origin))
        XCTAssertEqual(HealthKitMapper.record(run(), as: .runningWorkout, origin: Self.origin)?.duration_seconds, 1800)
    }

    func testOriginPolicyFailsClosed() {
        let policy = OriginPolicy(allowedOrigins: [Self.origin, "com.strava", "com.apple.health"])
        XCTAssertEqual(policy.decide(Self.origin.uppercased()), .allowed)
        for held in ["com.strava", "COM.Strava.stravaride", "com.ouraring.oura", "com.\u{FF53}trava", "x-oura_v2",
                     "com.mystrava", "com.s.trava", "com.strava\u{20DD}"] {
            XCTAssertEqual(policy.decide(held), .policyHold, held)
        }
        XCTAssertEqual(policy.decide("com.unknown"), .notAllowed)
        XCTAssertEqual(policy.decide(nil), .missing)
        for odd in ["com.\u{0455}trava", "com.str\u{200B}ava", Self.origin + "\n"] {
            XCTAssertNotEqual(OriginPolicy(allowedOrigins: [odd]).decide(odd), .allowed, odd)
        }
        XCTAssertEqual(policy.decide(" "), .missing)
        XCTAssertEqual(OriginPolicy(allowedOrigins: []).decide(Self.origin), .notAllowed)
    }

    func testAppleDeviceIdentifierIsRemovedFromOrigin() {
        XCTAssertEqual(OriginPolicy.normalized("com.apple.health.00000000-0000-0000-0000-000000000000"), "com.apple.health")
        XCTAssertEqual(OriginPolicy.normalized("com.apple.Health"), "com.apple.Health")
        XCTAssertEqual(OriginPolicy.normalized("com.example.app"), "com.example.app")
    }

    func testErrorsAreTranslatedWithoutMessages() {
        let cases: [(HKError.Code, HealthKitBridgeError)] = [
            (.errorHealthDataUnavailable, .deviceUnsupported), (.errorDatabaseInaccessible, .deviceLocked),
            (.errorAuthorizationNotDetermined, .authorizationNotRequested), (.errorAuthorizationDenied, .notEntitled),
            (.errorNoData, .healthKit(code: HKError.Code.errorNoData.rawValue)),
        ]
        for (code, expected) in cases {
            XCTAssertEqual(HealthKitBridgeError.translate(HKError(code)) as? HealthKitBridgeError, expected)
        }
        let other = NSError(domain: "x", code: 1, userInfo: [NSLocalizedDescriptionKey: "the user"])
        XCTAssertEqual(HealthKitBridgeError.translate(other) as? HealthKitBridgeError, .unexpected)
        XCTAssertTrue(HealthKitBridgeError.translate(CancellationError()) is CancellationError)
    }

    func testReadsAreBoundedAndTimeOut() async throws {
        let bridge = HealthKitBridge(origins: OriginPolicy(allowedOrigins: [Self.origin]))
        for (from, to, limit) in [(start, start, 10), (start, start + 1, 0), (start, start + 1, 10_001)] {
            do {
                _ = try await bridge.readPage(.stepCount, from: from, to: to, limit: limit)
                XCTFail("unbounded read accepted")
            } catch { XCTAssertEqual(error as? HealthKitBridgeError, .invalidRequest) }
        }
        XCTAssertThrowsError(try HealthKitBridge.decode(Data("junk".utf8)))
        do {
            try await HealthKitBridge.withTimeout(.milliseconds(20)) { try await Task.sleep(for: .seconds(20)) }
            XCTFail("no timeout")
        } catch { XCTAssertEqual(error as? HealthKitBridgeError, .timedOut) }
    }

    /// Writes a signed envelope for the Python receiver to verify (see tooling/native_checks.py).
    func testWriteInteropEnvelope() throws {
        let environment = ProcessInfo.processInfo.environment
        guard let out = environment["KORAS_HANDOFF_OUT"], let hex = environment["KORAS_HANDOFF_KEY"] else {
            throw XCTSkip("interop output not requested")
        }
        let bytes = stride(from: 0, to: hex.count, by: 2).map { offset -> UInt8 in
            let from = hex.index(hex.startIndex, offsetBy: offset)
            return UInt8(hex[from..<hex.index(from, offsetBy: 2)], radix: 16)!
        }
        let envelope = NativeHandoffEnvelope(
            scope: HandoffScope(tenantID: "tenant-a", subjectID: "subject-1", consentGrantID: "native-grant"),
            permissions: BridgeType.allCases.map { PermissionGrant(native_type: $0.rawValue, granted: true) },
            records: try records(), createdAt: Date(timeIntervalSince1970: 1780315200))
        let sealed = try HandoffSigner.seal(envelope, key: SymmetricKey(data: Data(bytes)))
        let folder = URL(fileURLWithPath: out)
        try sealed.payload.write(to: folder.appendingPathComponent("ios_healthkit.json"))
        try Data(sealed.signature.utf8).write(to: folder.appendingPathComponent("ios_healthkit.sig"))
    }
}
